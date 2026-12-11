import hashlib
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from reel_factory import google, providers, store
from reel_factory.media import align_words, normalize
from reel_factory.models import Caption, Claim, ReelSpec, RenderSpec, Scene, Source, TimedScene
from reel_factory.quality import package_valid


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "STATE", tmp_path)
    with store.connect() as db:
        yield db


@pytest.fixture
def spec():
    return ReelSpec(
        title="Missing is not zero",
        topic="EDA",
        objective="Distinguish missing from zero",
        hook="Empty is not zero",
        hook_type="myth",
        scenes=[
            Scene(
                template="comparison",
                title="EMPTY IS UNKNOWN",
                narration=(
                    "Your friend's test mark isn't entered. Should that count as zero? We don't know what score they earned."
                    if i == 0
                    else "A missing value means an observation is unavailable. That differs from a measured zero. Imagine a student whose mark is not entered yet. We do not know it."
                ),
                takeaway="Investigate the context",
                labels=["Unknown", "Zero"],
            )
            for i in range(3)
        ]
        + [
            Scene(
                template="analogy",
                title="CHECK THE CONTEXT",
                narration="Always check why an observation is missing before choosing a replacement. There is no universal answer for every dataset. Understand your data and explain your assumptions clearly. Save for interviews.",
                takeaway="Save for interviews",
                labels=["Check first"],
            )
        ],
        claims=[Claim(text="Missing differs from zero", source_ids=["official"])],
        sources=[
            Source(
                id="official",
                url="https://pandas.pydata.org/docs/user_guide/missing_data.html",
                title="Missing data",
                text="Missing values have distinct semantics.",
                retrieved_at=datetime.now(timezone.utc).isoformat(),
                sha256="a" * 64,
            )
        ],
        instagram_caption="Learn EDA",
        thumbnail_headline="EMPTY IS NOT ZERO",
        hashtags=["#EDA"],
    )


def test_polling_and_reordered_rows_do_not_duplicate_jobs(db, spec):
    first = store.add_job(db, "input-a", spec, 0)
    again = store.add_job(db, "input-b", spec, 3)
    assert first == again
    assert db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1


def test_restart_keeps_stage_and_error(db, spec):
    job = store.add_job(db, "input-a", spec, 0)
    store.update(db, job, "Uploading", output_dir="/tmp/example")
    store.update(db, job, "NeedsAuth", "Expired token")
    row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
    assert row["output_dir"] == "/tmp/example" and row["error"] == "Expired token"
    assert db.execute("SELECT COUNT(*) FROM events WHERE job_id=?", (job,)).fetchone()[0] == 2


def test_invented_source_is_rejected(spec):
    payload = spec.model_dump()
    payload["claims"][0]["source_ids"] = ["fabricated"]
    with pytest.raises(ValidationError):
        ReelSpec.model_validate(payload)


def test_invalid_scene_timing_and_captions_rejected(spec):
    args = dict(
        title=spec.title,
        thumbnail_headline=spec.thumbnail_headline,
        duration_frames=1350,
        audio="jobs/test/mix.wav",
        scenes=[TimedScene(scene=spec.scenes[0], from_frame=1, duration_frames=1349)],
        captions=[],
    )
    with pytest.raises(ValidationError):
        RenderSpec(**args)
    args["scenes"] = [TimedScene(scene=spec.scenes[0], from_frame=0, duration_frames=1350)]
    args["captions"] = [Caption(text="late", startMs=44000, endMs=47000)]
    with pytest.raises(ValidationError):
        RenderSpec(**args)


def test_captions_preserve_script_spelling():
    result = align_words(
        "NumPy makes arrays.",
        [
            {"text": "numpy", "start": 0, "end": 0.4},
            {"text": "makes", "start": 0.4, "end": 0.7},
            {"text": "arrays", "start": 0.7, "end": 1.2},
        ],
        1.3,
    )
    assert "".join(c.text for c in result) == "NumPy makes arrays."
    assert all(c.endMs > c.startMs for c in result)
    assert normalize("E D A!") == ["eda"]
    assert normalize("187") == normalize("one hundred eighty seven")


def test_visual_contract_prevents_hidden_labels_and_invented_table_data():
    base = dict(title="Example", narration="Example narration", takeaway="Check first")
    with pytest.raises(ValidationError, match="two axis labels"):
        Scene(**base, template="scatter", labels=["(1, 2)", "(2, 3)", "(3, 4)"], values=[1, 2, 2, 3])
    with pytest.raises(ValidationError, match="exactly two labels"):
        Scene(**base, template="comparison", labels=["A", "B", "Hidden C"])
    with pytest.raises(ValidationError, match="row text only"):
        Scene(**base, template="table", labels=["Missing | ?"], values=[0])
    scene = Scene(**base, template="flow", flow_kind="fork", labels=["Heat", "Sales", "Swimming"])
    assert scene.flow_kind == "fork"


def test_modified_artifact_invalidates_checkpoint(tmp_path, spec, monkeypatch):
    path = tmp_path / "final.mp4"
    path.write_bytes(b"original")
    store.dump_json(
        tmp_path / "manifest.json",
        {
            "qa_passed": True,
            "spec_sha256": hashlib.sha256(spec.model_dump_json().encode()).hexdigest(),
            "files": [{"name": "final.mp4", "sha256": hashlib.sha256(b"original").hexdigest()}],
        },
    )
    assert package_valid(tmp_path, spec)
    path.write_bytes(b"corrupt")
    assert not package_valid(tmp_path, spec)


def test_old_package_remains_playable_but_explicit_speed_rebuilds(tmp_path, spec, monkeypatch):
    path = tmp_path / "final.mp4"
    path.write_bytes(b"original")
    store.dump_json(
        tmp_path / "manifest.json",
        {
            "qa_passed": True,
            "playback_speed": 1.0,
            "spec_sha256": hashlib.sha256(spec.model_dump_json().encode()).hexdigest(),
            "files": [{"name": "final.mp4", "sha256": hashlib.sha256(b"original").hexdigest()}],
        },
    )
    monkeypatch.setenv("PLAYBACK_SPEED", "1.3")
    assert package_valid(tmp_path, spec)
    assert not package_valid(tmp_path, spec, expected_speed=1.3)


def test_export_caption_timing_tracks_faster_playback(spec):
    from reel_factory.media import export_captions

    render = RenderSpec(
        title=spec.title,
        thumbnail_headline=spec.thumbnail_headline,
        playback_speed=1.3,
        duration_frames=1350,
        audio="",
        scenes=[TimedScene(scene=spec.scenes[0], from_frame=0, duration_frames=1350)],
        captions=[Caption(text="Example", startMs=1300, endMs=2600, timestampMs=1950, confidence=0.8)],
    )
    exported = export_captions(render)
    assert exported[0] == {
        "text": "Example",
        "startMs": 1000,
        "endMs": 2000,
        "timestampMs": 1500,
        "confidence": 0.8,
    }
    assert render.captions[0].startMs == 1300


def test_quota_exhaustion_skips_sibling_keys(db, monkeypatch):
    monkeypatch.setattr(providers, "connect", lambda: store.connect())
    monkeypatch.setattr(
        providers, "credentials", lambda: [("same", "secret1"), ("same", "secret2"), ("other", "secret3")]
    )
    calls = []

    class Response:
        def __init__(self, code):
            self.status_code = code
            self.is_success = code == 200
            self.text = "daily quota"

        def json(self):
            return {"ok": True}

    def post(*a, **kw):
        calls.append(kw["headers"]["x-goog-api-key"])
        return Response(429 if len(calls) == 1 else 200)

    monkeypatch.setattr(providers.httpx, "post", post)
    assert providers.gemini({}, "test") == {"ok": True}
    assert calls == ["secret1", "secret3"]


def test_key_slots_keep_primary_and_fallback_order(monkeypatch):
    from reel_factory import config

    monkeypatch.setenv("GEMINI_ENABLED_SLOTS", "3,1,2,4,1,invalid")
    for slot in range(1, 5):
        monkeypatch.setenv(f"GEMINI_API_KEY_{slot}", f"test-key-{slot}")
        monkeypatch.setenv(f"GEMINI_PROJECT_{slot}", f"project-{slot}")
    assert [key for _, key in config.credentials()] == [
        "test-key-3",
        "test-key-1",
        "test-key-2",
        "test-key-4",
    ]


def test_missing_google_token_is_explicit(tmp_path, monkeypatch):
    monkeypatch.setattr(google, "STATE", tmp_path)
    with pytest.raises(google.NeedsAuth):
        google.clients()


def test_sheet_status_sync_preserves_the_creation_timestamp(db, monkeypatch):
    timestamp = "2026-12-06T10:00:00+05:30"
    db.execute(
        "INSERT INTO inputs(id,topic,payload,status) VALUES (?,?,?,?)", ("input", "EDA", "{}", "Ready")
    )
    db.commit()
    rows = [["input_id", "topic"], ["input", "EDA", "", "", "Queued", timestamp, ""]]
    writes = []
    monkeypatch.setattr(google, "clients", lambda: (None, None))
    monkeypatch.setattr(google, "sheet_values", lambda _, tab: rows if tab == "Topics" else [[]])
    monkeypatch.setattr(google, "write_values", lambda _, name, values: writes.append((name, values)))
    google.sync_status(db)
    assert writes == [("'Topics'!E2", [["Ready", timestamp, ""]])]


def test_unchanged_sheet_poll_does_not_spend_write_quota(db, spec, monkeypatch):
    db.execute("INSERT INTO inputs(id,topic,payload,status) VALUES ('input','EDA','{}','Ready')")
    job_id = store.add_job(db, "input", spec, 0)
    store.update(db, job_id, "Ready")
    rows = {
        "Topics": [google.HEADERS["Topics"], ["input", "EDA", "", "", "Ready", "2026-12-11T00:00:00Z"]],
        "Reels": [google.HEADERS["Reels"], [job_id, spec.topic, spec.title, "Ready"]],
    }
    monkeypatch.setattr(google, "clients", lambda: (None, None))
    monkeypatch.setattr(google, "sheet_values", lambda _, tab: rows[tab])

    def no_write(*args, **kwargs):
        raise AssertionError("Unchanged polling must not write to Sheets")

    monkeypatch.setattr(google, "write_values", no_write)
    monkeypatch.setattr(google, "execute", no_write)
    google.sync_status(db)
    google.sync_status(db)


def test_interactions_reads_final_output_without_thoughts(monkeypatch):
    def request(payload, model, **kwargs):
        assert kwargs["interactions"] and payload["store"] is False
        assert payload["response_format"]["mime_type"] == "application/json"
        return {
            "status": "completed",
            "steps": [
                {"type": "thought", "content": [{"type": "text", "text": "not JSON"}]},
                {"type": "model_output", "content": [{"type": "text", "text": '{"ok":true}'}]},
            ],
        }

    monkeypatch.setattr(providers, "gemini", request)
    assert providers.generate_json("Check", {"type": "object"}) == {"ok": True}


def test_cloud_model_fallback_does_not_change_key_slots_or_start_local_generation(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite")
    monkeypatch.setenv("GEMINI_ENABLED_SLOTS", "3")
    calls = []

    def request(payload, model, **kwargs):
        from reel_factory.config import setting

        assert setting("GEMINI_ENABLED_SLOTS") == "3"
        calls.append(model)
        if model == "gemini-3.8-flash":
            raise providers.ProviderUnavailable("Gemini HTTP 503")
        return {
            "status": "completed",
            "steps": [{"type": "model_output", "content": [{"type": "text", "text": '{"ok":true}'}]}],
        }

    def no_local(*args, **kwargs):
        raise AssertionError("Local fallback must not run after a successful cloud fallback")

    monkeypatch.setattr(providers, "gemini", request)
    monkeypatch.setattr(providers.httpx, "stream", no_local)
    assert providers.generate_json("Check", {"type": "object"}) == {"ok": True}
    assert calls == ["gemini-3.8-flash", "gemini-3.5-flash-lite"]


def test_private_google_config_preserves_keys_and_rejects_invalid_input(tmp_path, monkeypatch):
    from dotenv import dotenv_values

    from reel_factory.setup_google import GOOGLE_FIELDS, save_google_settings

    for field in GOOGLE_FIELDS:
        monkeypatch.setenv(field, "before")
    target = tmp_path / ".env"
    target.write_text("# keep comment\nGEMINI_API_KEY_1=existing-test-key\n")
    values = dict(
        zip(GOOGLE_FIELDS, ["123-test.apps.googleusercontent.com", "GOCSPX-test", "AIzaTest", "123"])
    )
    save_google_settings(values, target)
    assert dotenv_values(target)["GEMINI_API_KEY_1"] == "existing-test-key"
    assert "# keep comment" in target.read_text()
    assert target.stat().st_mode & 0o777 == 0o600
    before = target.read_bytes()
    with pytest.raises(ValueError):
        save_google_settings({**values, "GOOGLE_APP_ID": "invalid\nvalue"}, target)
    assert target.read_bytes() == before


def test_live_content_contract_attaches_trusted_evidence(spec, monkeypatch, tmp_path):
    from reel_factory import content

    monkeypatch.setattr(content, "research", lambda *args: spec.sources)
    monkeypatch.setattr(content, "STATE", tmp_path)

    def generate(prompt, schema, **kwargs):
        if schema["title"] == "Review":
            return {"passed": True, "issues": []}
        return {"reels": [spec.model_dump(exclude={"sources", "version"})]}

    monkeypatch.setattr(content, "generate_json", generate)
    batch = content.produce("EDA", 1)
    assert batch.reels[0].sources == spec.sources
    assert batch.reels[0].narration == spec.narration


def test_critic_failure_is_bounded(spec, monkeypatch, tmp_path):
    from reel_factory import content

    monkeypatch.setattr(content, "research", lambda *args: spec.sources)
    monkeypatch.setattr(content, "STATE", tmp_path)
    calls = []
    prompts = []

    def generate(prompt, schema, **kwargs):
        calls.append(schema["title"])
        prompts.append(prompt)
        return (
            {"passed": False, "issues": ["Unsupported teaching claim"]}
            if schema["title"] == "Review"
            else {"reels": [spec.model_dump(exclude={"sources", "version"})]}
        )

    monkeypatch.setattr(content, "generate_json", generate)
    with pytest.raises(ValueError, match="three validation passes"):
        content.produce("EDA", 1)
    assert len(calls) == 6
    assert "PREVIOUS DRAFT" in prompts[2]
    assert spec.title in prompts[2]


def test_short_initial_draft_is_repaired_before_editorial_review(spec, monkeypatch, tmp_path):
    from reel_factory import content

    monkeypatch.setattr(content, "research", lambda *args: spec.sources)
    monkeypatch.setattr(content, "STATE", tmp_path)
    short = spec.model_dump(exclude={"sources", "version"})
    for scene in short["scenes"][:-1]:
        scene["narration"] = (
            "A missing value means the observation is unavailable, which differs from a measured zero."
        )
    calls = []

    def generate(prompt, schema, **kwargs):
        calls.append((schema["title"], prompt))
        if schema["title"] == "Review":
            return {"passed": True, "issues": []}
        if schema["title"] == "NarrationRepair":
            return {"narrations": [s.narration for s in spec.scenes]}
        return {"reels": [short if len(calls) == 1 else spec.model_dump(exclude={"sources", "version"})]}

    monkeypatch.setattr(content, "generate_json", generate)
    assert content.produce("EDA", 1).reels[0] == spec
    assert [c[0] for c in calls] == ["DraftBatch", "NarrationRepair", "Review"]
    assert "100-125" in calls[1][1] and "Reel 1:" in calls[1][1]


def test_long_opening_is_repaired_without_replaying_old_word_count_feedback(spec, monkeypatch, tmp_path):
    from reel_factory import content

    monkeypatch.setattr(content, "research", lambda *args: spec.sources)
    monkeypatch.setattr(content, "STATE", tmp_path)
    draft = spec.model_dump(exclude={"sources", "version"})
    draft["scenes"][0]["narration"] = draft["scenes"][1]["narration"]
    calls = []

    def generate(prompt, schema, **kwargs):
        calls.append((schema["title"], prompt))
        if schema["title"] == "Review":
            return {"passed": True, "issues": []}
        return {"reels": [draft if len(calls) == 1 else spec.model_dump(exclude={"sources", "version"})]}

    monkeypatch.setattr(content, "generate_json", generate)
    assert content.produce("EDA", 1).reels[0] == spec
    assert [c[0] for c in calls] == ["DraftBatch", "DraftBatch", "Review"]
    assert "opening has" in calls[1][1] and "10-22" in calls[1][1]


def test_failed_content_retry_resumes_saved_candidate_and_feedback(spec, monkeypatch, tmp_path):
    from reel_factory import content

    monkeypatch.setattr(content, "research", lambda *args: spec.sources)
    monkeypatch.setattr(content, "STATE", tmp_path)
    retry_prompts = []
    approved = False

    def generate(prompt, schema, **kwargs):
        if schema["title"] == "Review":
            return {"passed": approved, "issues": [] if approved else ["Clarify the example caveat"]}
        if approved:
            retry_prompts.append(prompt)
        return {"reels": [spec.model_dump(exclude={"sources", "version"})]}

    monkeypatch.setattr(content, "generate_json", generate)
    with pytest.raises(ValueError, match="three validation passes"):
        content.produce("EDA", 1)
    checkpoint = content.draft_checkpoint("EDA", 1, "", spec.sources)
    assert checkpoint.exists()
    approved = True
    assert content.produce("EDA", 1).reels[0] == spec
    assert "PREVIOUS DRAFT" in retry_prompts[0]
    assert "Clarify the example caveat" in retry_prompts[0]
    assert not checkpoint.exists()


def test_application_owns_the_exact_cta(spec):
    from reel_factory.content import ReelDraft, branded_payload

    payload = spec.model_dump(exclude={"sources", "version"})
    payload["scenes"][-1]["narration"] = payload["scenes"][-1]["narration"].replace(
        "Save for interviews.", "SAVE FOR INTERVIEWS!"
    )
    result = branded_payload(ReelDraft.model_validate(payload))
    narration = result["scenes"][-1]["narration"]
    assert narration.endswith("Save for interviews.")
    assert narration.lower().count("save for interviews") == 1


def test_cta_is_not_repeated_in_earlier_scenes(spec):
    from reel_factory.content import branded_payload

    payload = spec.model_dump()
    payload["scenes"][0]["narration"] += " Save for interviews!"
    payload["scenes"][-1]["narration"] += " Save for interviews."
    result = branded_payload(payload)
    assert " ".join(s["narration"] for s in result["scenes"]).lower().count("save for interviews") == 1
    assert result["scenes"][-1]["narration"].endswith("Save for interviews.")


def test_visual_numbers_reject_invented_proof_bars(spec):
    from reel_factory.content import validate_visual_numbers

    scene = spec.scenes[0].model_copy(
        update={"template": "bars", "labels": ["Association", "Proof"], "values": [100.0, 15.0]}
    )
    candidate = spec.model_copy(update={"scenes": [scene, *spec.scenes[1:]]})
    with pytest.raises(ValueError, match="bar value 100 is absent"):
        validate_visual_numbers(candidate)
    scene = scene.model_copy(
        update={
            "narration": "Our observed means are eighty five and fifty six point seven.",
            "values": [85.0, 56.7],
        }
    )
    validate_visual_numbers(spec.model_copy(update={"scenes": [scene, *spec.scenes[1:]]}))


def test_narration_repair_recovers_invalid_candidate_and_preserves_visuals(spec, monkeypatch, tmp_path):
    from reel_factory import content

    monkeypatch.setattr(content, "STATE", tmp_path)
    prompts = []

    def generate(prompt, schema, **kwargs):
        prompts.append(prompt)
        if schema["title"] == "Review":
            assert spec.sources[0].text in prompt
            return {"passed": True, "issues": []}
        if len(prompts) == 1:
            return {"narrations": ["Too short."] * len(spec.scenes)}
        return {"narrations": [s.narration for s in spec.scenes]}

    monkeypatch.setattr(content, "generate_json", generate)
    updated = content.repair(spec, "Narration transcription mismatch 25%")
    assert updated == spec
    assert "Too short." in prompts[1]
    assert "75–145" in prompts[1]


def test_narration_repair_rejects_unsupported_rewrite_after_bounded_attempts(spec, monkeypatch, tmp_path):
    from reel_factory import content

    monkeypatch.setattr(content, "STATE", tmp_path)
    calls = []

    def generate(prompt, schema, **kwargs):
        calls.append(schema["title"])
        if schema["title"] == "Review":
            return {"passed": False, "issues": ["Added an unsupported guarantee"]}
        return {"narrations": [s.narration for s in spec.scenes]}

    monkeypatch.setattr(content, "generate_json", generate)
    with pytest.raises(ValueError, match="three validation passes"):
        content.repair(spec, "Narration transcription mismatch 25%")
    assert len(calls) == 6


def test_critic_receives_user_requirements(spec, monkeypatch):
    from reel_factory import content

    def generate(prompt, schema, **kwargs):
        assert "Explain the expiration caveat" in prompt
        return {"passed": False, "issues": ["Missing expiration caveat"]}

    monkeypatch.setattr(content, "generate_json", generate)
    assert not content.review_reels(
        [spec], content.evidence(spec.sources), "Explain the expiration caveat"
    ).passed


def test_verify_keeps_delivered_and_archived_jobs_in_their_states(db, spec, tmp_path, monkeypatch):
    from contextlib import nullcontext

    from typer.testing import CliRunner

    from reel_factory import cli, quality

    directory = tmp_path / "ready"
    directory.mkdir()
    (directory / "picture.mp4").write_bytes(b"video")
    (directory / "manifest.json").write_text("unchanged")
    render = RenderSpec(
        title=spec.title,
        thumbnail_headline=spec.thumbnail_headline,
        duration_frames=1350,
        scenes=[TimedScene(scene=spec.scenes[0], from_frame=0, duration_frames=1350)],
        captions=[],
        audio="",
    )
    store.dump_json(directory / "render-spec.json", render.model_dump())
    store.dump_json(directory / "timing.json", {"voice": {}})
    for job_id, status in (("delivered", "Ready"), ("old", "Archived")):
        db.execute(
            "INSERT INTO jobs(id,input_id,spec,fingerprint,status,output_dir) VALUES (?,?,?,?,?,?)",
            (job_id, "input", spec.model_dump_json(), job_id, status, str(directory)),
        )
    db.commit()
    monkeypatch.setattr(cli, "connect", lambda: nullcontext(db))
    monkeypatch.setattr(cli, "worker_lock", nullcontext)
    calls = []

    def validate(*args):
        calls.append(args)
        return {"passed": True, "duration_seconds": 45}

    monkeypatch.setattr(quality, "validate_export", validate)
    monkeypatch.setattr(quality, "manifest", lambda *args: None)
    result = CliRunner().invoke(cli.app, ["verify"])
    assert result.exit_code == 0, result.output
    assert len(calls) == 1
    assert dict(db.execute("SELECT id,status FROM jobs")) == {"delivered": "Ready", "old": "Archived"}
