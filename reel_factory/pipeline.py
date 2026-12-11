import hashlib
import json
import shutil
import time
from pathlib import Path

from . import google
from .config import OUTPUT, RENDERER, ROOT, setting
from .content import produce, repair
from .eda import seed_batch
from .media import finalize, mix_audio, run, voice_and_timing
from .models import ReelSpec, StoryCue
from .profiles import LEGACY, STORY, current_profile
from .quality import manifest, package_valid, validate_export
from .research import NeedsSources
from .store import add_job, dump_json, today, update


def queue_batch(db, topic, count=4, seed=False, input_id=None, notes="", urls=None):
    input_id = input_id or hashlib.sha256(f"{topic.lower().strip()}|{today()}".encode()).hexdigest()[:12]
    db.execute(
        "INSERT OR IGNORE INTO inputs(id,topic,payload) VALUES (?,?,?)",
        (
            input_id,
            topic,
            json.dumps(
                {
                    "notes": notes,
                    "urls": urls,
                    "pacing_profile": LEGACY if seed else current_profile(),
                    "delivery_mode": "local-only" if seed else "automatic",
                }
            ),
        ),
    )
    db.commit()
    existing = db.execute("SELECT id FROM jobs WHERE input_id=?", (input_id,)).fetchall()
    if existing:
        return [j["id"] for j in existing]
    try:
        db.execute("UPDATE inputs SET status='Researching',error=NULL WHERE id=?", (input_id,))
        db.commit()
        history = [
            json.loads(r[0])["objective"]
            for r in db.execute(
                "SELECT spec FROM jobs WHERE status!='Archived' AND updated_at >= datetime('now','-30 days')"
            )
        ]
        batch = seed_batch() if seed else produce(topic, count, notes, urls, history)
        payload = json.loads(db.execute("SELECT payload FROM inputs WHERE id=?", (input_id,)).fetchone()[0])
        payload["story_cues"] = {
            f"{input_id}-{i + 1:02d}": [c.model_dump() for c in cues]
            for i, cues in enumerate(batch.story_cues)
        }
        db.execute("UPDATE inputs SET payload=? WHERE id=?", (json.dumps(payload), input_id))
        ids = [add_job(db, input_id, reel, i) for i, reel in enumerate(batch.reels[:count])]
        db.execute("UPDATE inputs SET status='Queued',error=NULL WHERE id=?", (input_id,))
        db.commit()
        return ids
    except Exception as exc:
        status = "NeedsSources" if isinstance(exc, NeedsSources) else "Failed"
        db.execute("UPDATE inputs SET status=?,error=? WHERE id=?", (status, str(exc)[:1500], input_id))
        db.commit()
        raise


def package(directory, spec):
    (directory / "script.txt").write_text(spec.narration)
    (directory / "caption.txt").write_text(spec.instagram_caption + "\n\n" + " ".join(spec.hashtags))
    (directory / "sources.txt").write_text(
        "\n\n".join(
            f"{s.title}\n{s.url}\nRetrieved: {s.retrieved_at}\nSHA256: {s.sha256}" for s in spec.sources
        )
    )
    dump_json(directory / "storyboard.json", spec.model_dump())


def process(db, job_id, *, provider="auto", upload=False):
    job = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if job is None:
        raise ValueError("Unknown job")
    parent = db.execute("SELECT payload FROM inputs WHERE id=?", (job["input_id"],)).fetchone()
    payload = json.loads(parent[0]) if parent else {}
    profile = payload.get("pacing_profile", LEGACY)
    cues = [StoryCue.model_validate(c) for c in payload.get("story_cues", {}).get(job_id, [])]
    checkpoint_options = {"expected_profile": STORY, "expected_speed": 1} if profile == STORY else {}
    if job["status"] == "Ready" or (job["status"] == "LocalReady" and not upload):
        if job["output_dir"] and package_valid(
            Path(job["output_dir"]), ReelSpec.model_validate_json(job["spec"]), **checkpoint_options
        ):
            return Path(job["output_dir"])
    if shutil.disk_usage(ROOT).free < float(setting("MIN_FREE_GB", "10")) * 1e9:
        raise RuntimeError("Less than configured free disk reserve; production paused")
    day = job["local_day"] or today()
    directory = Path(job["output_dir"]) if job["output_dir"] else OUTPUT / day / job_id
    directory.mkdir(parents=True, exist_ok=True)
    spec = ReelSpec.model_validate_json(job["spec"])
    started = time.monotonic()
    update(db, job_id, "Voicing", output_dir=str(directory), local_day=day)
    try:
        # A valid existing final package is a durable stage checkpoint, including after upload crashes.
        if not package_valid(directory, spec, **checkpoint_options):
            for attempt in range(3):
                try:
                    render, voice = voice_and_timing(
                        spec, directory, job_id, provider, profile=profile, cues=cues
                    )
                    break
                except ValueError as exc:
                    if attempt == 2 or not any(word in str(exc) for word in ("duration", "transcription")):
                        raise
                    spec = repair(spec, str(exc), profile=profile, cues=cues)
                    update(db, job_id, "Writing", spec=spec.model_dump_json())
            package(directory, spec)
            dump_json(directory / "captions.json", [c.model_dump() for c in render.captions])
            mix_audio(directory, render)
            public = RENDERER / "public" / "jobs" / job_id
            public.mkdir(parents=True, exist_ok=True)
            shutil.copy2(directory / "mix.wav", public / "mix.wav")
            dump_json(directory / "render-spec.json", render.model_dump())
            update(db, job_id, "Rendering")
            run(
                ["node", "render.ts", directory / "render-spec.json", directory],
                cwd=RENDERER,
                log=directory / "render.log",
            )
            finalize(directory)
            update(db, job_id, "Validating")
            report = validate_export(directory, render, voice)
            if not report["passed"]:
                raise ValueError(
                    "Export QA failed: " + ", ".join(k for k, ok in report["checks"].items() if not ok)
                )
            manifest(directory, spec, report)
            dump_json(
                directory / "production.json",
                {"elapsed_seconds": time.monotonic() - started, "job_id": job_id, "voice": voice},
            )
        if upload:
            update(db, job_id, "Uploading")
            google.upload(directory, job_id, day)
            update(db, job_id, "Ready", ready_day=today())
        else:
            update(db, job_id, "LocalReady")
        return directory
    except Exception as exc:
        update(db, job_id, "NeedsAuth" if isinstance(exc, google.NeedsAuth) else "Failed", str(exc)[:1800])
        raise


def summarize_inputs(db):
    """Make terminal partial failures visible and retryable instead of Processing forever."""
    for item in db.execute("SELECT id FROM inputs").fetchall():
        jobs = db.execute("SELECT id,status,error FROM jobs WHERE input_id=?", (item[0],)).fetchall()
        if not jobs:
            continue
        active = [job for job in jobs if job["status"] != "Archived"]
        failed = [job for job in active if job["status"] == "Failed"]
        if not active:
            status = "Archived"
        elif all(job["status"] == "Ready" for job in active):
            status = "Ready"
        elif all(job["status"] in ("Ready", "LocalReady") for job in active):
            status = "LocalReady"
        elif all(job["status"] in ("Ready", "Failed") for job in active) and failed:
            status = "Failed" if len(failed) == len(active) else "PartialFailed"
        else:
            status = "Processing"
        error = (
            f"{len(failed)} of {len(active)} reels failed. Set this row's status to Retry. "
            + "; ".join(f"{job['id']}: {job['error']}" for job in failed)
            if status in ("Failed", "PartialFailed")
            else None
        )
        db.execute("UPDATE inputs SET status=?,error=? WHERE id=?", (status, error, item[0]))
    db.commit()


def pending_jobs(db):
    return db.execute("""
        SELECT jobs.id FROM jobs LEFT JOIN inputs ON inputs.id=jobs.input_id
        WHERE jobs.status NOT IN ('Ready','Failed','Archived')
          AND COALESCE(json_extract(inputs.payload,'$.delivery_mode'),
              CASE WHEN jobs.input_id='eda-seed-v1' THEN 'local-only' ELSE 'automatic' END) != 'local-only'
        ORDER BY CASE WHEN json_extract(inputs.payload,'$.revision_of') IS NOT NULL THEN 0 ELSE 1 END,
                 jobs.updated_at,jobs.id
    """).fetchall()


def worker_once(db):
    summarize_inputs(db)
    google.initialize()
    completed = db.execute("SELECT COUNT(*) FROM jobs WHERE ready_day=?", (today(),)).fetchone()[0]
    capacity = max(0, int(setting("DAILY_LIMIT", "4")) - completed)
    pending = pending_jobs(db)
    if capacity and not pending:
        for item in google.intake():
            existing = db.execute("SELECT status FROM inputs WHERE id=?", (item["id"],)).fetchone()
            retry = (
                item.get("status") == "Retry"
                and existing
                and existing["status"] in ("Failed", "PartialFailed", "NeedsSources")
            )
            interrupted = existing and existing["status"] == "Researching"
            if existing and not retry and not interrupted:
                continue
            if retry:
                for job in db.execute(
                    "SELECT id FROM jobs WHERE input_id=? AND status='Failed'", (item["id"],)
                ).fetchall():
                    update(db, job["id"], "Queued")
                db.execute("UPDATE inputs SET status='Queued',error=NULL WHERE id=?", (item["id"],))
                db.commit()
            try:
                queue_batch(db, item["topic"], input_id=item["id"], notes=item["notes"], urls=item["urls"])
            except Exception:
                pass
            break  # Expand at most one broad topic per cycle; drain its jobs before planning more.
    google.sync_status(db)
    jobs = pending_jobs(db)
    for job in jobs:
        if capacity <= 0:
            break
        try:
            process(db, job["id"], provider=setting("VOICE_PROVIDER", "auto"), upload=True)
            capacity -= 1
            google.sync_status(db)
        except google.NeedsAuth:
            break
        except Exception:
            continue
    summarize_inputs(db)
    google.sync_status(db)
