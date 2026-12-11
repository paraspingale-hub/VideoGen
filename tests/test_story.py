import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from reel_factory import pipeline, revisions, store, story_audio, story_eda
from reel_factory.models import Source, StoryCue
from reel_factory.profiles import (
    STORY,
    pacing_checks,
    resolve_label_cues,
    story_holds,
    validate_cues,
    validate_story_language,
)
from reel_factory.quality import package_valid


@pytest.fixture
def story(tmp_path, monkeypatch):
    paths = ["eda11.htm", "missing_data.html", "eda35h.htm", "eda33q.htm", "eda351.htm"]
    sources = [
        Source(
            id=str(i),
            url=f"https://example.org/{p}",
            title=p,
            text="Evidence fixture",
            retrieved_at="2026-12-11T00:00:00+00:00",
            sha256="a" * 64,
        )
        for i, p in enumerate(paths)
    ]
    monkeypatch.setattr(story_eda, "research", lambda _: sources)
    (tmp_path / "state").mkdir()
    monkeypatch.setattr(store, "STATE", tmp_path / "state")
    monkeypatch.setattr(revisions, "STATE", tmp_path / "state")
    return story_eda.story_batch()


def test_authored_examples_and_cues_share_numbers_and_meaning(story):
    assert len(story.reels) == 4
    for spec, cues in zip(story.reels, story.story_cues):
        assert 100 <= len(spec.narration.split()) <= 125
        assert spec.narration.endswith("Save for interviews.")
        validate_cues(spec, cues)
    orders = story.reels[2].scenes[1].values
    assert sum(orders) / len(orders) == 300
    assert sorted(orders)[len(orders) // 2] == 100
    assert sum([80, 90]) / 2 == 85
    assert round(sum([80, 90, 0]) / 3, 1) == 56.7
    assert "possible" in story.reels[3].narration
    assert story.reels[3].scenes[1].template == "hypothesis"


def test_reveal_cannot_silently_point_to_wrong_words_or_objects(story):
    spec = story.reels[0]
    with pytest.raises(ValueError, match="exactly once"):
        validate_cues(spec, [StoryCue(scene_index=1, label_index=0, anchor="not actually spoken")])
    with pytest.raises(ValueError, match="missing label"):
        validate_cues(spec, [StoryCue(scene_index=1, label_index=7, anchor="He entered minutes")])
    with pytest.raises(ValueError, match="only one"):
        validate_cues(spec, story.story_cues[0] * 2)


def test_fast_speech_with_long_silence_does_not_pass_pacing():
    render = SimpleNamespace(playback_speed=1, scenes=[])
    # A 50-second video can still contain a rushed explanation. Do not divide words by video duration.
    checks, wpm = pacing_checks(
        render, {"speech_seconds": 30, "inserted_pause_seconds": 20, "duration": 50}, 120
    )
    assert wpm == 240 and not checks["speaking_rate"] and not checks["bounded_holds"]
    checks, wpm = pacing_checks(
        render, {"speech_seconds": 45, "inserted_pause_seconds": 3.7, "duration": 48.7}, 110
    )
    assert all(checks.values()) and 140 <= wpm <= 165


def test_unsupported_instant_action_is_held_but_a_caution_is_allowed():
    with pytest.raises(ValueError, match="unsupported instantly"):
        validate_story_language(SimpleNamespace(narration="It instantly returns the right answer."))
    validate_story_language(SimpleNamespace(narration="It does not instantly guarantee the right answer."))


def test_copied_card_anchor_resolves_only_a_unique_spoken_value(story):
    scene = story.reels[1].scenes[1].model_copy(deep=True)
    cue = StoryCue(scene_index=0, label_index=2, anchor=scene.labels[2])
    resolved = resolve_label_cues([scene], [cue])
    assert resolved[0].anchor == "eighty-five."
    scene.narration += " Again, eighty-five."
    with pytest.raises(ValueError, match="no unique spoken"):
        resolve_label_cues([scene], [cue])
    with pytest.raises(ValueError, match="exactly once"):
        resolve_label_cues([scene], [cue.model_copy(update={"anchor": "an invented phrase"})])


def test_natural_audio_preserves_holds_captions_and_spoken_reveals(story, tmp_path, monkeypatch):
    spec, cues = story.reels[1], story.story_cues[1]
    calls = []
    waves = [
        np.zeros(round(len(s.narration.split()) / 145 * 60 * 24000), dtype=np.float32) for s in spec.scenes
    ]

    def synthesize(*args):
        calls.append(True)
        return waves

    def transcribe(path, cache):
        cursor, words = 0, []
        for scene, wave, hold in zip(spec.scenes, waves, story_holds(len(waves))):
            step = len(wave) / 24000 / len(scene.narration.split())
            for i, word in enumerate(scene.narration.split()):
                words.append({"text": word, "start": cursor + i * step, "end": cursor + (i + 0.9) * step})
            cursor += len(wave) / 24000 + hold
        return {"text": spec.narration, "words": words, "model": "fixture"}

    monkeypatch.setattr(story_audio, "synthesize_scenes", synthesize)
    monkeypatch.setattr(story_audio, "transcript", transcribe)
    render, voice = story_audio.story_voice_and_timing(spec, tmp_path, "test", "kokoro", cues)
    assert 45 <= render.duration_frames / 30 <= 55
    assert render.playback_speed == 1 and render.pacing_profile == STORY
    assert 140 <= voice["speaking_wpm"] <= 165
    offset = 0
    for i, (scene, wave, hold) in enumerate(zip(spec.scenes, waves, story_holds(len(waves)))):
        first = offset
        offset += len(scene.narration.split())
        assert (
            render.captions[offset - 1].endMs
            <= (sum(len(w) for w in waves[: i + 1]) / 24000 + sum(story_holds(len(waves))[:i])) * 1000 + 1
        )
        if i:
            assert render.captions[first].startMs - render.captions[first - 1].endMs >= 390
    for cue in cues:
        timed = render.scenes[cue.scene_index]
        reveal = next(r for r in timed.reveals if r.label_index == cue.label_index)
        assert 0 <= reveal.at_frame < timed.duration_frames
    number = next(c for c in render.captions if c.text.strip() == "fifty-six")
    result_scene = render.scenes[2]
    number_reveal = next(r for r in result_scene.reveals if r.label_index == 1)
    assert abs(number_reveal.at_frame + result_scene.from_frame - number.startMs / 1000 * 30) <= 1
    again, _ = story_audio.story_voice_and_timing(spec, tmp_path, "test", "kokoro", cues)
    assert again == render and len(calls) == 1


def test_revision_is_idempotent_and_preserves_original_jobs(story, monkeypatch):
    monkeypatch.setattr(revisions, "story_batch", lambda: story.model_copy(deep=True))
    with store.connect() as db:
        db.execute("INSERT INTO inputs(id,topic,payload,status) VALUES ('old','EDA','{}','Ready')")
        for i, spec in enumerate(story.reels):
            job = store.add_job(db, "old", spec, i)
            store.update(db, job, "Ready", ready_day=store.today())
        before = [tuple(r) for r in db.execute("SELECT * FROM jobs ORDER BY id")]
        revision_id, ids = revisions.queue_eda_revision(db, "old", review=False)
        assert len(ids) == 4 and all(j.startswith("old-story-v2-") for j in ids)
        assert revisions.queue_eda_revision(db, "old", review=False) == (revision_id, ids)
        assert [tuple(r) for r in db.execute("SELECT * FROM jobs WHERE input_id='old' ORDER BY id")] == before
        assert db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 8
        payload = json.loads(
            db.execute("SELECT payload FROM inputs WHERE id=?", (revision_id,)).fetchone()[0]
        )
        assert payload["revision_of"] == "old" and payload["pacing_profile"] == STORY
        assert len(payload["story_cues"]) == 4


def test_new_batch_snapshots_profile_without_altering_reel_schema(story, monkeypatch):
    monkeypatch.setattr(pipeline, "produce", lambda *args: story)
    monkeypatch.setenv("PACING_PROFILE", STORY)
    with store.connect() as db:
        ids = pipeline.queue_batch(db, "EDA", input_id="future")
        payload = json.loads(db.execute("SELECT payload FROM inputs WHERE id='future'").fetchone()[0])
        assert payload["pacing_profile"] == STORY and len(payload["story_cues"]) == 4
        saved = json.loads(db.execute("SELECT spec FROM jobs WHERE id=?", (ids[0],)).fetchone()[0])
        assert "pacing_profile" not in saved and "visual_cues" not in saved


def test_local_ready_upload_reuses_package_and_preserves_profile(story, tmp_path, monkeypatch):
    directory = tmp_path / "output"
    directory.mkdir()
    spec = story.reels[0]
    (directory / "final.mp4").write_bytes(b"verified-video")
    store.dump_json(
        directory / "manifest.json",
        {
            "qa_passed": True,
            "pacing_profile": STORY,
            "playback_speed": 1,
            "spec_sha256": hashlib.sha256(spec.model_dump_json().encode()).hexdigest(),
            "files": [{"name": "final.mp4", "sha256": hashlib.sha256(b"verified-video").hexdigest()}],
        },
    )
    uploads = []
    monkeypatch.setattr(pipeline.google, "upload", lambda *args: uploads.append(args))
    monkeypatch.setattr(
        pipeline,
        "voice_and_timing",
        lambda *args, **kwargs: pytest.fail("A validated local revision must not be regenerated for upload"),
    )
    with store.connect() as db:
        db.execute(
            "INSERT INTO inputs(id,topic,payload) VALUES ('new','EDA',?)",
            (json.dumps({"pacing_profile": STORY}),),
        )
        job = store.add_job(db, "new", spec, 0)
        store.update(db, job, "LocalReady", output_dir=str(directory))
        assert pipeline.process(db, job, upload=True) == directory
        assert uploads and db.execute("SELECT status FROM jobs WHERE id=?", (job,)).fetchone()[0] == "Ready"
    monkeypatch.setenv("PLAYBACK_SPEED", "1.3")
    assert package_valid(directory, spec, expected_profile=STORY, expected_speed=1)


def test_revision_delivers_before_other_topics_and_offline_seed_never_auto_uploads(story, monkeypatch):
    monkeypatch.setattr(pipeline.google, "initialize", lambda: None)
    monkeypatch.setattr(pipeline.google, "intake", lambda: [])
    monkeypatch.setattr(pipeline.google, "sync_status", lambda db: None)
    attempted = []

    def deliver(db, job_id, **kwargs):
        attempted.append(job_id)
        store.update(db, job_id, "Ready", ready_day=store.today())

    monkeypatch.setattr(pipeline, "process", deliver)
    with store.connect() as db:
        db.execute(
            "INSERT INTO inputs(id,topic,payload) VALUES ('new','EDA',?)",
            (json.dumps({"revision_of": "old", "pacing_profile": STORY}),),
        )
        db.execute("INSERT INTO inputs(id,topic,payload) VALUES ('other','Other','{}')")
        db.execute("INSERT INTO inputs(id,topic,payload) VALUES ('eda-seed-v1','EDA','{}')")
        store.add_job(db, "eda-seed-v1", story.reels[0], 0)
        store.add_job(db, "other", story.reels[1], 0)
        for i, spec in enumerate(story.reels):
            store.add_job(db, "new", spec, i, revision_of=f"old-{i}")
        pipeline.worker_once(db)
        pipeline.worker_once(db)
        assert attempted == [f"new-{i + 1:02d}" for i in range(4)]
        assert db.execute("SELECT status FROM jobs WHERE input_id='eda-seed-v1'").fetchone()[0] == "Queued"
