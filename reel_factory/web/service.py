"""Dashboard data and queue operations. Generation remains in the existing worker."""

import fcntl
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path

from .. import google
from ..config import OUTPUT, ROOT, STATE, credentials, setting
from ..models import ReelSpec
from ..profiles import STORY, current_profile
from ..quality import package_valid
from ..research import REGISTRY, public_url, registered_urls
from ..store import read_json, today

WORKER_LABEL = "local.backbench-bytes.worker"
APP_ID = "backbench-bytes-dashboard"
ASSETS = {
    "final.mp4",
    "thumbnail.png",
    "script.txt",
    "caption.txt",
    "storyboard.json",
    "sources.txt",
    "captions.json",
    "qa-report.json",
    "audio-license.json",
    "manifest.json",
}
RETRY_STATES = {"Failed", "PartialFailed", "NeedsSources"}


class DashboardError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def safe_error(message):
    text = str(message or "")
    text = re.sub(r"AIza[\w-]+|GOCSPX-[\w-]+|Bearer\s+[^\s,]+", "[private]", text, flags=re.I)
    text = re.sub(
        r"(access_token|refresh_token|api_key|key|code|client_secret)=([^\s&]+)",
        r"\1=[private]",
        text,
        flags=re.I,
    )
    text = re.sub(r"/Users/[^\s,;]+", "[local file]", text)
    return text[:800]


class SheetsGateway:
    def sheets(self):
        _, sheets = google.clients()
        # Bound dashboard network calls without changing the production client's defaults.
        transport = getattr(sheets._http, "http", sheets._http)
        transport.timeout = 12
        return sheets

    def read_topics(self):
        sheets = self.sheets()
        return google.sheet_values(sheets, "Topics")

    def append(self, row):
        sheets = self.sheets()
        google.execute(
            sheets.spreadsheets()
            .values()
            .append(
                spreadsheetId=google.destinations()["sheet"],
                range="'Topics'!A:G",
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": [row]},
            )
        )

    def retry(self, number, notes, urls):
        sheets = self.sheets()
        # One update preserves both the topic and its stable input ID.
        google.write_values(sheets, f"'Topics'!C{number}:E{number}", [[notes, urls, "Retry"]])


class WorkerController:
    def __init__(self, state=STATE, root=ROOT):
        self.state, self.root = Path(state), Path(root)
        self.auth_process = None
        self._auth_lock = threading.Lock()

    def status(self):
        result = {"enabled": False, "running": False, "last_exit": None, "interval_seconds": 300}
        try:
            proc = subprocess.run(
                ["launchctl", "print", f"gui/{os.getuid()}/{WORKER_LABEL}"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            result["enabled"] = proc.returncode == 0
            result["running"] = bool(re.search(r"^\s*state = running$", proc.stdout, re.M))
            match = re.search(r"last exit code = (-?\d+)", proc.stdout)
            result["last_exit"] = int(match[1]) if match else None
            # Also recognize a CLI worker/verification holding the shared lock.
            if (self.state / "worker.lock").exists():
                opened = subprocess.run(
                    ["lsof", "-t", str(self.state / "worker.lock")], capture_output=True, text=True, timeout=3
                )
                result["running"] = result["running"] or bool(opened.stdout.strip())
        except (OSError, subprocess.TimeoutExpired):
            pass
        result["reconnecting"] = self.auth_process is not None and self.auth_process.poll() is None
        return result

    def kick(self):
        status = self.status()
        if status["running"]:
            return {"started": False, "message": "The worker is already busy. Your topic stays in the queue."}
        if not status["enabled"]:
            raise DashboardError(
                "The background worker is not installed. Run the project scheduler setup first.", 409
            )
        proc = subprocess.run(
            ["launchctl", "kickstart", f"gui/{os.getuid()}/{WORKER_LABEL}"], capture_output=True, timeout=5
        )
        if proc.returncode:
            raise DashboardError(
                "Could not wake the worker. Your topic is saved; the next scheduled check will retry.", 503
            )
        return {"started": True, "message": "The worker will check your queue now."}

    def reconnect(self):
        with self._auth_lock:
            if self.auth_process is not None and self.auth_process.poll() is None:
                return {"message": "Google connection is already open.", "url": "http://localhost:8765"}
            self.state.mkdir(parents=True, exist_ok=True)
            path = self.state / "dashboard-google-setup.log"
            descriptor = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
            with os.fdopen(descriptor, "a") as log:
                self.auth_process = subprocess.Popen(
                    [str(self.root / ".venv/bin/reel-factory"), "google-setup"],
                    cwd=self.root,
                    stdout=log,
                    stderr=log,
                    start_new_session=True,
                )
        return {"message": "Google setup is opening in your browser.", "url": "http://localhost:8765"}


class DashboardService:
    def __init__(self, state=STATE, output=OUTPUT, gateway=None, controller=None):
        self.state, self.output = Path(state), Path(output)
        self.gateway = gateway or SheetsGateway()
        self.controller = controller or WorkerController(self.state)
        self._cache_lock = threading.RLock()
        self._mutation_lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="dashboard-sheets")
        self._future = None
        self._rows, self._sheet_error = [], None
        self._updated, self._epoch = 0, 0

    def close(self):
        self._pool.shutdown(wait=False, cancel_futures=True)

    def refresh(self, force=False):
        with self._cache_lock:
            if self._future is not None and not self._future.done():
                return self._future
            if not force and self._updated and time.monotonic() - self._updated < 60:
                return self._future
            epoch = self._epoch
            self._future = self._pool.submit(self.gateway.read_topics)

            def complete(future):
                try:
                    rows = future.result()
                    if not rows or rows[0][:7] != google.HEADERS["Topics"]:
                        raise ValueError("Unexpected Topics headers")
                    error = None
                except google.NeedsAuth:
                    rows, error = None, "Reconnect Google to access your Sheet and Drive."
                except Exception:
                    rows, error = None, "Google is unavailable. Your local reels are still available."
                with self._cache_lock:
                    if epoch != self._epoch:
                        return
                    if rows is not None:
                        self._rows = rows
                    self._sheet_error, self._updated = error, time.monotonic()

            self._future.add_done_callback(complete)
            return self._future

    @contextmanager
    def database(self):
        path = self.state / "factory.sqlite3"
        if not path.exists():
            yield None
            return
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=3)) as db:
            db.row_factory = sqlite3.Row
            yield db

    @contextmanager
    def intake_lock(self):
        self.state.mkdir(parents=True, exist_ok=True)
        with self._mutation_lock, (self.state / "dashboard-intake.lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def _remember(self, rows):
        with self._cache_lock:
            self._epoch += 1
            self._rows, self._sheet_error, self._updated = rows, None, time.monotonic()

    def _topic_rows(self):
        try:
            rows = self.gateway.read_topics()
        except google.NeedsAuth as exc:
            raise DashboardError("Reconnect Google before submitting or retrying a topic.", 503) from exc
        except Exception as exc:
            raise DashboardError(
                "Could not reach Google. Retry this submission when the connection returns.", 503
            ) from exc
        if not rows or rows[0][:7] != google.HEADERS["Topics"]:
            raise DashboardError(
                "The Topics tab has unexpected headers. Restore its original columns first.", 409
            )
        return rows

    def validate_topic(self, topic, urls):
        if not urls and not registered_urls(topic):
            raise DashboardError("Add at least one official documentation link for this topic.", 422)
        for url in urls:
            try:
                public_url(url)
            except (ValueError, OSError, RuntimeError) as exc:
                raise DashboardError(
                    "Source links must be readable public HTTPS documentation URLs.", 422
                ) from exc

    def submit(self, submission):
        payload = submission.model_dump()
        self.validate_topic(payload["topic"], payload["urls"])
        with self.intake_lock():
            rows = self._topic_rows()
            existing = next((r for r in rows[1:] if r and r[0] == payload["submission_id"]), None)
            if existing:
                old = existing + [""] * 7
                old_urls = [u.strip() for u in old[3].replace("\n", ",").split(",") if u.strip()]
                if (old[1], old[2], old_urls) != (payload["topic"], payload["notes"], payload["urls"]):
                    raise DashboardError(
                        "This submission ID already belongs to a different topic. Start a new submission.",
                        409,
                    )
            else:
                row = [
                    payload["submission_id"],
                    payload["topic"],
                    payload["notes"],
                    "\n".join(payload["urls"]),
                    "",
                    "",
                    "",
                ]
                try:
                    self.gateway.append(row)
                except Exception as exc:
                    # Never retry an uncertain append with a new ID: it may have succeeded remotely.
                    raise DashboardError(
                        "Could not confirm the submission. Retry the same form; its ID prevents duplicates.",
                        503,
                    ) from exc
                rows.append(row)
            self._remember(rows)
        try:
            wake = self.controller.kick()
        except DashboardError as exc:
            wake = {"started": False, "message": str(exc)}
        return {"id": payload["submission_id"], "duplicate": bool(existing), "worker": wake}

    def retry(self, input_id, changes):
        with self.database() as db:
            item = db.execute("SELECT * FROM inputs WHERE id=?", (input_id,)).fetchone() if db else None
            jobs = (
                db.execute("SELECT COUNT(*) FROM jobs WHERE input_id=?", (input_id,)).fetchone()[0]
                if db
                else 0
            )
        if item is None:
            raise DashboardError("This batch is still waiting for intake.", 409)
        if item["status"] not in RETRY_STATES:
            raise DashboardError("Only failed batches or batches needing sources can be retried.", 409)
        if jobs and changes:
            raise DashboardError(
                "This batch already has scripts. Retry its failed reels without changing the input.", 409
            )
        with self.intake_lock():
            rows = self._topic_rows()
            found = next(((i, r) for i, r in enumerate(rows[1:], 2) if r and r[0] == input_id), None)
            if found is None:
                raise DashboardError(
                    "This topic is missing from the Sheet. Restore its original row before retrying.", 409
                )
            number, row = found
            row = row + [""] * (7 - len(row))
            notes = changes.get("notes", row[2])
            urls = changes.get("urls", [u.strip() for u in row[3].replace("\n", ",").split(",") if u.strip()])
            self.validate_topic(row[1], urls)
            try:
                self.gateway.retry(number, notes, "\n".join(urls))
            except Exception as exc:
                raise DashboardError(
                    "Could not confirm the retry. Check the connection and try again.", 503
                ) from exc
            row[2:5] = [notes, "\n".join(urls), "Retry"]
            rows[number - 1] = row
            self._remember(rows)
        try:
            wake = self.controller.kick()
        except DashboardError as exc:
            wake = {"started": False, "message": str(exc)}
        return {"id": input_id, "worker": wake}

    def snapshot(self):
        self.refresh()
        with self._cache_lock:
            rows = [r.copy() for r in self._rows]
            sheet_error = self._sheet_error
            checked = bool(self._updated)
        batches, jobs, completed, archived_ids = {}, [], 0, set()
        with self.database() as db:
            if db:
                archived_ids = {r[0] for r in db.execute("SELECT id FROM inputs WHERE status='Archived'")}
                completed = db.execute("SELECT COUNT(*) FROM jobs WHERE ready_day=?", (today(),)).fetchone()[
                    0
                ]
                for item in db.execute(
                    "SELECT * FROM inputs WHERE status!='Archived' ORDER BY created_at DESC"
                ):
                    payload = json.loads(item["payload"])
                    batches[item["id"]] = {
                        "id": item["id"],
                        "topic": item["topic"],
                        "status": item["status"],
                        "error": safe_error(item["error"]),
                        "created_at": item["created_at"],
                        "notes": payload.get("notes", ""),
                        "urls": payload.get("urls") or [],
                        "reels": [],
                        "pacing_profile": payload.get("pacing_profile", "legacy-v1"),
                        "revision_of": payload.get("revision_of"),
                    }
                records = db.execute("""SELECT jobs.id, jobs.input_id, jobs.status, jobs.error,
                    jobs.output_dir, jobs.updated_at,
                    json_extract(jobs.spec,'$.title') AS title,
                    json_extract(jobs.spec,'$.topic') AS topic
                    FROM jobs
                    LEFT JOIN inputs ON inputs.id = jobs.input_id
                    WHERE jobs.status!='Archived'
                    ORDER BY COALESCE(inputs.created_at, jobs.updated_at) DESC, jobs.id ASC""").fetchall()
                for job in records:
                    directory = Path(job["output_dir"]) if job["output_dir"] else None
                    qa, delivery = {}, {}
                    if directory and directory.resolve().is_relative_to(self.output.resolve()):
                        for filename, target in (("qa-report.json", qa), ("delivery.json", delivery)):
                            try:
                                target.update(read_json(directory / filename))
                            except (OSError, ValueError):
                                pass
                    approved = (
                        job["status"] in {"Ready", "LocalReady", "NeedsAuth"} and qa.get("passed") is True
                    )
                    reel = {
                        "id": job["id"],
                        "input_id": job["input_id"],
                        "title": job["title"],
                        "topic": job["topic"],
                        "status": job["status"],
                        "error": safe_error(job["error"]),
                        "updated_at": job["updated_at"],
                        "available": approved,
                        "duration": qa.get("duration_seconds"),
                        "qa_passed": qa.get("passed"),
                        "drive_url": delivery.get("link") if job["status"] == "Ready" else None,
                        "batch_topic": batches.get(job["input_id"], {}).get("topic", job["topic"]),
                    }
                    jobs.append(reel)
                    if job["input_id"] in batches:
                        batches[job["input_id"]]["reels"].append(reel)
        sheet_order = {}
        for number, row in enumerate(rows[1:], 2):
            row = row + [""] * (7 - len(row))
            if not row[1].strip():
                continue
            input_id = row[0] or f"unassigned-row-{number}"
            if row[4] == "Archived" or input_id in archived_ids:
                continue
            sheet_order[input_id] = number
            if input_id not in batches:
                batches[input_id] = {
                    "id": input_id,
                    "topic": row[1],
                    "status": "Queued",
                    "created_at": row[5],
                    "error": "",
                    "reels": [],
                    "notes": row[2],
                    "urls": [u.strip() for u in row[3].replace("\n", ",").split(",") if u.strip()],
                }
            elif row[4] == "Retry" and batches[input_id]["status"] in RETRY_STATES:
                batches[input_id]["status"] = "RetryQueued"
            # The Sheet contains the latest user-editable input; DB payloads can be older.
            batches[input_id]["notes"], batches[input_id]["urls"] = (
                row[2],
                [u.strip() for u in row[3].replace("\n", ",").split(",") if u.strip()],
            )
        for item in batches.values():
            auth_failed = next((r for r in item["reels"] if r["status"] == "NeedsAuth"), None)
            if auth_failed:
                item["status"] = "NeedsAuth"
                item["error"] = "Reconnect Google to finish saving this batch to Drive."
            item["ready_count"] = sum(r["status"] == "Ready" for r in item["reels"])
            item["available_count"] = sum(r["available"] for r in item["reels"])
            if (
                item["reels"]
                and all(r["status"] in {"Ready", "LocalReady"} for r in item["reels"])
                and item["available_count"] > item["ready_count"]
            ):
                item["status"] = "LocalReady"
            item["can_retry"] = item["status"] in RETRY_STATES
            item["can_edit_sources"] = not item["reels"] and item["can_retry"]
        dest = google.destinations()
        limit = int(setting("DAILY_LIMIT", "4"))
        voice_provider = setting("VOICE_PROVIDER", "auto")
        voice_label = {
            "kokoro": f"Kokoro ({setting('KOKORO_VOICE', 'am_fenrir')})",
            "gemini": f"Gemini ({setting('GEMINI_VOICE', 'Puck')})",
            "qwen": "Qwen (Ryan)",
            "auto": "Auto (Gemini / Qwen / Kokoro)",
        }.get(voice_provider, voice_provider)
        return {
            "batches": sorted(
                batches.values(),
                key=lambda x: (
                    not bool(x["created_at"]),
                    (x["created_at"] or "").replace(" ", "T"),
                    sheet_order.get(x["id"], 0),
                ),
                reverse=True,
            ),
            "reels": jobs,
            "usage": {
                "date": today(),
                "timezone": "Asia/Kolkata",
                "completed": completed,
                "limit": limit,
                "remaining": max(0, limit - completed),
            },
            "google": {
                "connected": checked and not sheet_error,
                "checking": not checked,
                "error": sheet_error,
            },
            "worker": self.controller.status(),
            "profile": {
                "language": "English",
                "voice": voice_label,
                "speed": 1 if current_profile() == STORY else float(setting("PLAYBACK_SPEED", "1.0")),
                "pacing": "Natural pace · 45–55 seconds" if current_profile() == STORY else "Legacy pace",
                "enabled_keys": len(credentials()),
                "cta": "Save for interviews.",
                "registered_topics": sorted(REGISTRY.keys()),
            },
            "links": {
                "sheet": f"https://docs.google.com/spreadsheets/d/{dest['sheet']}/edit",
                "drive": f"https://drive.google.com/drive/folders/{dest['folder']}",
            },
        }

    def asset(self, job_id, name):
        if name not in ASSETS:
            raise DashboardError("File not found.", 404)
        with self.database() as db:
            job = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone() if db else None
        if job is None or job["status"] not in {"Ready", "LocalReady", "NeedsAuth"} or not job["output_dir"]:
            raise DashboardError("This reel is not ready for preview yet.", 404)
        directory = Path(job["output_dir"]).resolve()
        path = (directory / name).resolve()
        if not directory.is_relative_to(self.output.resolve()) or not path.is_relative_to(directory):
            raise DashboardError("File not found.", 404)
        try:
            spec = ReelSpec.model_validate_json(job["spec"])
            valid = package_valid(directory, spec)
        except ValueError:
            valid = False
        if not valid or not path.is_file():
            raise DashboardError("This package needs verification before it can be opened.", 409)
        slug = re.sub(r"[^a-z0-9]+", "-", spec.title.lower()).strip("-") or job_id
        filename = slug + (path.suffix if name == "final.mp4" else "-" + name)
        return path, filename
