"""Explicit, idempotent revisions preserve the delivered jobs and learning objectives."""

import json
from datetime import datetime, timezone

from .config import STATE
from .content import evidence, review_reels, validate_visual_numbers
from .models import ReelSpec
from .profiles import STORY
from .store import add_job, dump_json
from .story_eda import story_batch


def queue_eda_revision(db, original_id, *, review=True):
    original = db.execute("SELECT * FROM inputs WHERE id=?", (original_id,)).fetchone()
    if original is None or not (
        "exploratory" in original["topic"].lower() or original["topic"].lower().strip() == "eda"
    ):
        raise ValueError("Choose an existing four-reel EDA input to revise")
    input_id = original_id + "-story-v2"
    existing = db.execute("SELECT id FROM jobs WHERE input_id=? ORDER BY id", (input_id,)).fetchall()
    if existing:
        if len(existing) != 4:
            raise ValueError("Revision is incomplete; inspect the database before retrying")
        return input_id, [r[0] for r in existing]
    old_jobs = db.execute("SELECT * FROM jobs WHERE input_id=? ORDER BY id", (original_id,)).fetchall()
    if len(old_jobs) != 4:
        raise ValueError("EDA revision requires exactly four original reels")
    batch = story_batch()
    for spec, old in zip(batch.reels, old_jobs):
        spec.objective = ReelSpec.model_validate_json(old["spec"]).objective
        validate_visual_numbers(spec)
    if review:
        result = review_reels(
            batch.reels,
            evidence(batch.reels[0].sources),
            "Authored story-v2 revisions: 45–55 seconds, simple English, one continuous everyday example per reel. "
            "Check arithmetic, hook payoff, all visual labels and supported caveats. The ice-cream story is explicitly hypothetical.",
        )
        dump_json(STATE / "revision-reviews" / f"{input_id}.json", result.model_dump())
        if not result.passed:
            raise ValueError("Revision editorial review: " + "; ".join(result.issues))
    payload = {
        "notes": "Story-led EDA revisions: relatable examples, natural 45–55 second narration.",
        "urls": [s.url for s in batch.reels[0].sources],
        "pacing_profile": STORY,
        "revision_of": original_id,
        "story_cues": {
            f"{input_id}-{i + 1:02d}": [c.model_dump() for c in cues]
            for i, cues in enumerate(batch.story_cues)
        },
    }
    # One transaction: no half-created revision batch after an interrupted queue operation.
    try:
        db.execute(
            "INSERT INTO inputs(id,topic,payload) VALUES (?,?,?)",
            (input_id, original["topic"], json.dumps(payload)),
        )
        ids = [
            add_job(db, input_id, spec, i, revision_of=old["id"], commit=False)
            for i, (spec, old) in enumerate(zip(batch.reels, old_jobs))
        ]
        db.commit()
    except Exception:
        db.rollback()
        raise
    return input_id, ids


def sync_revision_row(db, input_id):
    from .web.service import SheetsGateway

    gateway = SheetsGateway()
    if any(row and row[0] == input_id for row in gateway.read_topics()[1:]):
        return
    row = db.execute("SELECT * FROM inputs WHERE id=?", (input_id,)).fetchone()
    payload = json.loads(row["payload"])
    gateway.append(
        [
            input_id,
            row["topic"],
            payload["notes"],
            "\n".join(payload["urls"]),
            row["status"],
            datetime.now(timezone.utc).isoformat(),
            "",
        ]
    )
