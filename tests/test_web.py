import base64
import copy
import json
import sqlite3
import uuid

import pytest
from fastapi.testclient import TestClient

from reel_factory import google, store
from reel_factory.models import Claim, ReelSpec, Scene, Source
from reel_factory.quality import manifest
from reel_factory.web import service as web_service
from reel_factory.web.app import create_app
from reel_factory.web.service import DashboardService, WorkerController

URL = "http://127.0.0.1:8766"


class FakeSheets:
    def __init__(self):
        self.rows = [google.HEADERS["Topics"].copy()]
        self.appends = 0
        self.retries = 0
        self.fail_after_append = False
        self.read_error = None

    def read_topics(self):
        if self.read_error:
            raise self.read_error
        return copy.deepcopy(self.rows)

    def append(self, row):
        self.rows.append(row.copy())
        self.appends += 1
        if self.fail_after_append:
            self.fail_after_append = False
            raise TimeoutError("response lost after remote commit")

    def retry(self, number, notes, urls):
        self.retries += 1
        self.rows[number - 1][2:5] = [notes, urls, "Retry"]


class FakeController:
    def __init__(self):
        self.kicks = 0

    def status(self):
        return {"enabled": True, "running": False, "last_exit": 0, "reconnecting": False}

    def kick(self):
        self.kicks += 1
        return {"started": True, "message": "Worker will check the queue."}

    def reconnect(self):
        return {"message": "Google setup opened.", "url": "http://localhost:8765"}


def sample_spec():
    narration = "A key identifies a stored value. Think of a name on a box that helps you find its contents. You can store an item and read it back using its key."
    return ReelSpec(
        title="Keys and values",
        topic="Redis",
        objective="Explain a key",
        hook="Find your data",
        hook_type="problem",
        scenes=[
            Scene(
                template="analogy",
                title="A labeled box",
                narration=narration + (" Save for interviews." if i == 3 else ""),
                takeaway="Find a value by its key",
                labels=["Key", "Value"],
            )
            for i in range(4)
        ],
        claims=[Claim(text="A key identifies data", source_ids=["docs"])],
        sources=[
            Source(
                id="docs",
                url="https://redis.io/docs/latest/",
                title="Redis docs",
                text="Keys name values.",
                retrieved_at="2026-12-11T00:00:00Z",
                sha256="a" * 64,
            )
        ],
        instagram_caption="Your exam friend explains keys.",
        thumbnail_headline="FIND YOUR DATA",
        hashtags=["#Redis"],
    )


@pytest.fixture
def dashboard(tmp_path, monkeypatch):
    state, output = tmp_path / "state", tmp_path / "output"
    state.mkdir()
    output.mkdir()
    monkeypatch.setattr(store, "STATE", state)
    monkeypatch.setattr(store, "init_dirs", lambda: None)
    monkeypatch.setenv("PLAYBACK_SPEED", "1.3")
    monkeypatch.setenv("GEMINI_ENABLED_SLOTS", "3")
    monkeypatch.setenv("GEMINI_API_KEY_3", "AIzaPrivateTestKeyDoNotExpose")
    spec = sample_spec()
    with store.connect() as db:
        db.execute("INSERT INTO inputs(id,topic,payload,status) VALUES ('existing','Redis','{}','Ready')")
        job_id = store.add_job(db, "existing", spec, 0)
        directory = output / "day" / job_id
        directory.mkdir(parents=True)
        (directory / "final.mp4").write_bytes(b"0123456789video")
        (directory / "thumbnail.png").write_bytes(
            base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aV5kAAAAASUVORK5CYII="
            )
        )
        for filename in ("script.txt", "caption.txt", "sources.txt"):
            (directory / filename).write_text(spec.narration if filename == "script.txt" else "Fixture text")
        store.dump_json(directory / "storyboard.json", spec.model_dump())
        store.dump_json(directory / "captions.json", [])
        store.dump_json(directory / "audio-license.json", {"license": "CC0"})
        qa = {"passed": True, "playback_speed": 1.3, "duration_seconds": 34.63}
        store.dump_json(directory / "qa-report.json", qa)
        manifest(directory, spec, qa)
        store.dump_json(
            directory / "delivery.json", {"link": "https://drive.google.com/drive/folders/example"}
        )
        store.update(db, job_id, "Ready", output_dir=str(directory), ready_day=store.today())
    gateway, controller = FakeSheets(), FakeController()
    gateway.rows.append(["existing", "Redis", "", "", "Ready", "2026-12-11T00:00:00Z", ""])
    service = DashboardService(state, output, gateway, controller)
    service._remember(gateway.read_topics())
    with TestClient(create_app(service), base_url=URL, raise_server_exceptions=False) as client:
        csrf = client.get("/api/overview").json()["csrf_token"]
        yield {
            "client": client,
            "headers": {"Origin": URL, "X-CSRF-Token": csrf},
            "service": service,
            "gateway": gateway,
            "controller": controller,
            "state": state,
            "output": output,
            "directory": directory,
            "job_id": job_id,
        }


def submission(**changes):
    return {
        "submission_id": uuid.uuid4().hex,
        "topic": "Binary search",
        "notes": "Simple English",
        "urls": [],
        **changes,
    }


def test_dashboard_reads_existing_reels_without_exposing_secrets_or_paths(dashboard):
    client = dashboard["client"]
    response = client.get("/api/overview")
    assert response.status_code == 200
    body = response.json()
    assert body["reels"][0]["available"] is True
    assert body["profile"]["enabled_keys"] == 1
    assert "AIzaPrivateTestKey" not in response.text
    assert str(dashboard["output"]) not in response.text
    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert dashboard["gateway"].appends == 0


def test_submission_goes_to_sheet_once_and_does_not_precreate_db_input(dashboard):
    client, headers = dashboard["client"], dashboard["headers"]
    payload = submission()
    first = client.post("/api/batches", json=payload, headers=headers)
    second = client.post("/api/batches", json=payload, headers=headers)
    assert first.status_code == second.status_code == 202
    assert second.json()["duplicate"] is True
    assert dashboard["gateway"].appends == 1
    with sqlite3.connect(dashboard["state"] / "factory.sqlite3") as db:
        assert (
            db.execute("SELECT COUNT(*) FROM inputs WHERE id=?", (payload["submission_id"],)).fetchone()[0]
            == 0
        )
    queued = client.get("/api/batches/" + payload["submission_id"]).json()
    assert queued["status"] == "Queued"


def test_same_id_cannot_be_reused_for_different_input(dashboard):
    payload = submission()
    client = dashboard["client"]
    assert client.post("/api/batches", json=payload, headers=dashboard["headers"]).status_code == 202
    response = client.post(
        "/api/batches", json={**payload, "notes": "Different lesson"}, headers=dashboard["headers"]
    )
    assert response.status_code == 409 and dashboard["gateway"].appends == 1


def test_uncertain_append_is_recovered_after_dashboard_restart(dashboard):
    payload = submission()
    dashboard["gateway"].fail_after_append = True
    first = dashboard["client"].post("/api/batches", json=payload, headers=dashboard["headers"])
    assert first.status_code == 503
    restarted = DashboardService(
        dashboard["state"], dashboard["output"], dashboard["gateway"], dashboard["controller"]
    )
    with TestClient(create_app(restarted), base_url=URL) as client:
        headers = {"Origin": URL, "X-CSRF-Token": client.get("/api/overview").json()["csrf_token"]}
        result = client.post("/api/batches", json=payload, headers=headers)
        assert result.status_code == 202 and result.json()["duplicate"] is True
    assert dashboard["gateway"].appends == 1


def test_unknown_topic_requires_documentation_and_keeps_queue_untouched(dashboard):
    response = dashboard["client"].post(
        "/api/batches", json=submission(topic="Unregistered subject"), headers=dashboard["headers"]
    )
    assert response.status_code == 422
    assert "official documentation" in response.json()["detail"]
    assert dashboard["gateway"].appends == 0


def test_private_source_and_blank_topic_rejected(dashboard):
    client, headers = dashboard["client"], dashboard["headers"]
    assert client.post("/api/batches", json=submission(topic="  "), headers=headers).status_code == 422
    assert (
        client.post(
            "/api/batches", json=submission(urls=["https://127.0.0.1/private"]), headers=headers
        ).status_code
        == 422
    )
    assert dashboard["gateway"].appends == 0


def test_wrong_host_origin_and_missing_csrf_cannot_submit(dashboard):
    client, payload = dashboard["client"], submission()
    assert client.post("/api/batches", json=payload).status_code == 403
    assert (
        client.post(
            "/api/batches",
            json=payload,
            headers={**dashboard["headers"], "Origin": "https://attacker.example"},
        ).status_code
        == 403
    )
    assert client.get("/api/overview", headers={"Host": "attacker.example:8766"}).status_code == 403
    assert client.get("/.env").status_code == 404
    assert client.get("/api/reels/existing-01/files/.env").status_code == 404
    assert dashboard["gateway"].appends == 0


def test_video_supports_seek_and_download(dashboard):
    client = dashboard["client"]
    url = f"/api/reels/{dashboard['job_id']}/files/final.mp4"
    response = client.get(url, headers={"Range": "bytes=2-5"})
    assert response.status_code == 206 and response.content == b"2345"
    assert response.headers["accept-ranges"] == "bytes"
    assert client.head(url).headers["content-length"] == "15"
    assert "attachment" in client.get(url + "?download=true").headers["content-disposition"]
    assert client.get(url, headers={"Range": "bytes=100-200"}).status_code == 416


def test_changed_package_and_symlink_cannot_be_served(dashboard):
    url = f"/api/reels/{dashboard['job_id']}/files/final.mp4"
    (dashboard["directory"] / "caption.txt").write_text("Corrupted")
    assert dashboard["client"].get(url).status_code == 409
    video = dashboard["directory"] / "final.mp4"
    video.unlink()
    private = dashboard["state"] / "secret.txt"
    private.write_text("not for the browser")
    video.symlink_to(private)
    response = dashboard["client"].get(url)
    assert response.status_code == 404 and "not for the browser" not in response.text


def test_retry_partial_failure_keeps_successful_reel(dashboard):
    state = dashboard["state"]
    with sqlite3.connect(state / "factory.sqlite3") as db:
        spec = db.execute("SELECT spec FROM jobs LIMIT 1").fetchone()[0]
        db.execute("UPDATE inputs SET status='PartialFailed' WHERE id='existing'")
        db.execute(
            "INSERT INTO jobs(id,input_id,spec,fingerprint,status,error) VALUES ('existing-02','existing',?,'failed','Failed','Speech failed')",
            (spec,),
        )
    response = dashboard["client"].post("/api/batches/existing/retry", json={}, headers=dashboard["headers"])
    assert response.status_code == 202 and dashboard["gateway"].retries == 1
    with sqlite3.connect(state / "factory.sqlite3") as db:
        assert (
            db.execute("SELECT status FROM jobs WHERE id=?", (dashboard["job_id"],)).fetchone()[0] == "Ready"
        )
    assert dashboard["client"].get("/api/batches/existing").json()["status"] == "RetryQueued"


def test_retry_cannot_change_completed_scripts_or_retry_ready_batch(dashboard):
    client, headers = dashboard["client"], dashboard["headers"]
    assert client.post("/api/batches/existing/retry", json={}, headers=headers).status_code == 409
    with sqlite3.connect(dashboard["state"] / "factory.sqlite3") as db:
        db.execute("UPDATE inputs SET status='PartialFailed'")
    assert (
        client.post(
            "/api/batches/existing/retry", json={"notes": "Change the script"}, headers=headers
        ).status_code
        == 409
    )


def test_missing_sources_can_be_fixed_before_any_scripts_exist(dashboard, monkeypatch):
    with sqlite3.connect(dashboard["state"] / "factory.sqlite3") as db:
        db.execute(
            "INSERT INTO inputs(id,topic,payload,status) VALUES ('missing','New subject','{}','NeedsSources')"
        )
    dashboard["gateway"].rows.append(["missing", "New subject", "", "", "NeedsSources", "", ""])
    monkeypatch.setattr(web_service, "public_url", lambda url: None)
    response = dashboard["client"].post(
        "/api/batches/missing/retry",
        json={"notes": "Simple example", "urls": ["https://docs.example.com/guide"]},
        headers=dashboard["headers"],
    )
    assert response.status_code == 202
    row = dashboard["gateway"].rows[-1]
    assert row[2:5] == ["Simple example", "https://docs.example.com/guide", "Retry"]


def test_full_daily_limit_accepts_queue_without_generating_extra_reels(dashboard, monkeypatch):
    monkeypatch.setenv("DAILY_LIMIT", "1")
    response = dashboard["client"].post("/api/batches", json=submission(), headers=dashboard["headers"])
    assert response.status_code == 202
    overview = dashboard["client"].get("/api/overview").json()
    assert overview["usage"]["remaining"] == 0 and len(overview["reels"]) == 1


def test_busy_worker_is_not_started_again(monkeypatch):
    controller = WorkerController()
    monkeypatch.setattr(controller, "status", lambda: {"running": True})

    def no_spawn(*args, **kwargs):
        raise AssertionError("Must not start a second worker")

    monkeypatch.setattr(web_service.subprocess, "run", no_spawn)
    assert controller.kick()["started"] is False


def test_google_outage_keeps_local_reels_available(dashboard):
    dashboard["gateway"].read_error = RuntimeError("private transport details")
    future = dashboard["service"].refresh(force=True)
    with pytest.raises(RuntimeError):
        future.result(timeout=3)
    overview = dashboard["client"].get("/api/overview").json()
    assert overview["google"]["error"] and overview["reels"][0]["available"]
    assert "private transport details" not in json.dumps(overview)
    assert dashboard["client"].get(f"/api/reels/{dashboard['job_id']}/files/script.txt").status_code == 200


def test_error_messages_redact_credentials(dashboard):
    with sqlite3.connect(dashboard["state"] / "factory.sqlite3") as db:
        db.execute(
            "UPDATE inputs SET error='Failed key=secretthing and AIzaSecretValueHere and GOCSPX-SecretHere' "
        )
    text = dashboard["client"].get("/api/overview").text
    assert "secretthing" not in text and "AIzaSecretValueHere" not in text and "GOCSPX-SecretHere" not in text


def test_concurrent_same_id_submissions_append_once(dashboard, monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor

    original = dashboard["gateway"].append

    def slow_append(row):
        time.sleep(0.05)
        original(row)

    monkeypatch.setattr(dashboard["gateway"], "append", slow_append)
    payload = submission()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: dashboard["client"].post(
                    "/api/batches", json=payload, headers=dashboard["headers"]
                ),
                range(2),
            )
        )
    assert all(r.status_code == 202 for r in results)
    assert dashboard["gateway"].appends == 1


def test_auth_failure_explains_recovery_and_keeps_verified_local_video(dashboard):
    with sqlite3.connect(dashboard["state"] / "factory.sqlite3") as db:
        db.execute("UPDATE inputs SET status='Processing'")
        db.execute("UPDATE jobs SET status='NeedsAuth'")
    body = dashboard["client"].get("/api/overview").json()
    assert body["batches"][0]["status"] == "NeedsAuth"
    assert body["reels"][0]["available"] is True
    assert body["reels"][0]["drive_url"] is None
    assert dashboard["client"].get(f"/api/reels/{dashboard['job_id']}/files/final.mp4").status_code == 200


def test_story_revision_is_watchable_before_drive_allowance(dashboard, monkeypatch):
    monkeypatch.setenv("PACING_PROFILE", "story-v2")
    with sqlite3.connect(dashboard["state"] / "factory.sqlite3") as db:
        db.execute(
            "UPDATE inputs SET status='Processing',payload=?",
            (json.dumps({"pacing_profile": "story-v2", "revision_of": "original"}),),
        )
        db.execute("UPDATE jobs SET status='LocalReady'")
    body = dashboard["client"].get("/api/overview").json()
    batch = body["batches"][0]
    assert batch["status"] == "LocalReady" and batch["available_count"] == 1
    assert batch["ready_count"] == 0 and batch["revision_of"] == "original"
    assert body["profile"]["speed"] == 1 and "45–55" in body["profile"]["pacing"]
    assert body["reels"][0]["available"] and body["reels"][0]["drive_url"] is None
    assert dashboard["client"].get(f"/api/reels/{dashboard['job_id']}/files/final.mp4").status_code == 200


@pytest.fixture
def browser_page(dashboard):
    import socket
    import threading
    import time

    import uvicorn
    from playwright.sync_api import sync_playwright

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(dashboard["service"], port=port), log_level="error"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.02)
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch()
            except Exception as exc:
                pytest.skip(f"Install Chromium with uv run playwright install chromium: {type(exc).__name__}")
            page = browser.new_page(viewport={"width": 1440, "height": 1050})
            page.set_default_timeout(8000)
            page.goto(f"http://127.0.0.1:{port}")
            from playwright.sync_api import expect

            expect(page.locator("#reel-count")).to_have_text("1")
            yield page
            browser.close()
    finally:
        server.should_exit = True
        thread.join(5)
        sock.close()


def test_browser_submits_topic_and_shows_queued_batch(dashboard, browser_page):
    from playwright.sync_api import expect

    page = browser_page
    page.get_by_label("Topic").fill("   ")
    page.locator("#generate").click()
    expect(page.locator("#form-error")).to_contain_text("Enter a topic")
    page.get_by_label("Topic").fill("Binary search")
    page.locator("#generate").click()
    expect(page.locator("#toast")).to_contain_text("Topic saved")
    expect(page.locator(".batch-card").first).to_contain_text("Binary search")
    expect(page.locator("#batch-list")).to_contain_text("Waiting in queue")
    assert dashboard["gateway"].appends == 1
    page.reload()
    expect(page.locator(".batch-card").first).to_contain_text("Binary search")
    expect(page.locator("#topic")).to_have_value("")


def test_browser_recovers_uncertain_submission_without_duplicate_after_reload(dashboard, browser_page):
    from playwright.sync_api import expect

    dashboard["gateway"].fail_after_append = True
    page = browser_page
    page.locator("#topic").fill("Binary search")
    page.locator("#generate").click()
    expect(page.locator("#form-error")).to_contain_text("Could not confirm")
    page.reload()
    expect(page.locator("#topic")).to_have_value("Binary search")
    page.locator("#generate").click()
    expect(page.locator("#toast")).to_contain_text("No duplicate")
    assert dashboard["gateway"].appends == 1


def test_browser_requests_sources_then_accepts_supported_input(dashboard, browser_page, monkeypatch):
    from playwright.sync_api import expect

    page = browser_page
    page.locator("#topic").fill("Database normalization")
    page.locator("#generate").click()
    expect(page.locator("#form-error")).to_contain_text("official documentation")
    assert page.locator("#advanced").get_attribute("open") is not None
    monkeypatch.setattr(web_service, "public_url", lambda url: None)
    page.locator("#urls").fill("https://docs.example.com/guide")
    page.locator("#generate").click()
    expect(page.locator("#toast")).to_contain_text("Topic saved")
    assert dashboard["gateway"].rows[-1][3] == "https://docs.example.com/guide"


def test_browser_retry_and_missing_source_recovery(dashboard, browser_page, monkeypatch):
    from playwright.sync_api import expect

    with sqlite3.connect(dashboard["state"] / "factory.sqlite3") as db:
        db.execute(
            "INSERT INTO inputs(id,topic,payload,status,error) VALUES ('missing','New subject','{}','NeedsSources','Add official URLs')"
        )
    dashboard["gateway"].rows.append(["missing", "New subject", "", "", "NeedsSources", "", ""])
    dashboard["service"]._remember(dashboard["gateway"].read_topics())
    page = browser_page
    page.reload()
    page.get_by_role("button", name="Fix sources & retry").click()
    expect(page.locator("#retry-dialog")).to_be_visible()
    monkeypatch.setattr(web_service, "public_url", lambda url: None)
    page.locator("#retry-urls").fill("https://docs.example.com/guide")
    page.get_by_role("button", name="Save & retry").click()
    expect(page.locator("#toast")).to_contain_text("Retry queued")
    expect(page.locator("#retry-dialog")).not_to_be_visible()
    assert dashboard["gateway"].rows[-1][4] == "Retry"


def test_browser_library_navigation_search_and_mobile_layout(browser_page):
    from playwright.sync_api import expect

    page = browser_page
    page.get_by_role("link", name="My reels").click()
    expect(page.locator(".reel-card")).to_have_count(1)
    page.get_by_role("searchbox", name="Search reels").fill("No matching topic")
    expect(page.locator(".empty-state").filter(has_text="No reels match")).to_be_visible()
    page.get_by_role("searchbox", name="Search reels").fill("")
    expect(page.locator(".reel-card")).to_have_count(1)
    page.get_by_role("link", name="System status").click()
    expect(page.locator("#key-status")).to_have_text("1 enabled key")
    page.get_by_role("button", name="Check queue now").first.click()
    expect(page.locator("#toast")).to_contain_text("Worker will check")
    page.get_by_role("button", name="Reconnect Google", exact=True).last.click()
    expect(page.locator("#toast")).to_contain_text("Google setup opened")
    page.get_by_role("link", name="Create reels").click()
    page.keyboard.press("n")
    expect(page.locator("#topic")).to_be_focused()
    page.set_viewport_size({"width": 390, "height": 844})
    assert not page.evaluate("() => document.documentElement.scrollWidth > innerWidth")
    page.locator("#advanced summary").click()
    expect(page.locator("#notes")).to_be_visible()
    assert not page.evaluate("() => document.documentElement.scrollWidth > innerWidth")
    page.get_by_role("link", name="My reels").click()
    assert not page.evaluate("() => document.documentElement.scrollWidth > innerWidth")
    page.get_by_role("link", name="System status").click()
    assert not page.evaluate("() => document.documentElement.scrollWidth > innerWidth")


def test_batches_and_reels_sort_newest_first_and_thumbnail_cache(dashboard):
    client = dashboard["client"]
    first = submission(topic="Binary search")
    second = submission(topic="Redis")
    assert client.post("/api/batches", json=first, headers=dashboard["headers"]).status_code == 202
    assert client.post("/api/batches", json=second, headers=dashboard["headers"]).status_code == 202
    batches = client.get("/api/batches").json()
    assert [b["topic"] for b in batches[:2]] == ["Redis", "Binary search"]
    assert batches[-1]["id"] == "existing"

    with sqlite3.connect(dashboard["state"] / "factory.sqlite3") as db:
        spec = db.execute("SELECT spec FROM jobs LIMIT 1").fetchone()[0]
        db.execute(
            "INSERT INTO inputs(id,topic,payload,status,created_at) VALUES ('newer-batch','Binary search','{}','Ready','2026-12-12 00:00:00')"
        )
        db.execute(
            "INSERT INTO jobs(id,input_id,spec,fingerprint,status) VALUES ('ffff0000-01','newer-batch',?,'newer-fp','Ready')",
            (spec.replace("Keys and values", "Newer reel"),),
        )
    reels = client.get("/api/overview").json()["reels"]
    assert reels[0]["title"] == "Newer reel"
    thumb = client.get(f"/api/reels/{dashboard['job_id']}/files/thumbnail.png")
    assert thumb.status_code == 200 and thumb.headers["cache-control"] == "private, max-age=60"
    assert (
        client.get(f"/api/reels/{dashboard['job_id']}/files/final.mp4").headers["cache-control"] == "no-store"
    )


def test_browser_preview_toast_batch_filter_and_failed_reel_error(dashboard, browser_page):
    from playwright.sync_api import expect

    with sqlite3.connect(dashboard["state"] / "factory.sqlite3") as db:
        spec = db.execute("SELECT spec FROM jobs LIMIT 1").fetchone()[0]
        db.execute(
            "INSERT INTO inputs(id,topic,payload,status,created_at) VALUES ('other','Binary search','{}','PartialFailed','2026-12-12 00:00:00')"
        )
        db.execute(
            "INSERT INTO jobs(id,input_id,spec,fingerprint,status,error) VALUES ('other-01','other',?,'other-fp','Failed','Voice synthesis timed out')",
            (spec.replace("Keys and values", "Broken reel"),),
        )
    dashboard["gateway"].rows.append(
        ["other", "Binary search", "", "", "PartialFailed", "2026-12-12T00:00:00Z", ""]
    )
    dashboard["service"]._remember(dashboard["gateway"].read_topics())

    page = browser_page
    page.reload()
    page.get_by_role("button", name="View reels →").click()
    expect(page.locator("#batch-filter-bar")).to_be_visible()
    expect(page.locator("#batch-filter-label")).to_contain_text("Redis")
    expect(page.locator(".reel-card")).to_have_count(1)
    page.locator("#clear-batch-filter").click()
    expect(page.locator("#batch-filter-bar")).not_to_be_visible()
    expect(page.locator(".reel-card")).to_have_count(2)

    page.locator("#reel-filter").select_option("attention")
    expect(page.locator(".reel-card")).to_have_count(1)
    expect(page.locator(".reel-error")).to_contain_text("Voice synthesis timed out")

    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.locator("#reel-filter").select_option("ready")
    page.get_by_role("button", name="Preview Keys and values").click()
    expect(page.locator("#preview-dialog")).to_be_visible()
    page.get_by_role("tab", name="Script").click()
    expect(page.locator("#detail-text")).to_contain_text("A key identifies a stored value")
    page.get_by_role("button", name="Copy text").click()
    expect(page.locator("#toast")).to_be_visible()
    expect(page.locator("#toast")).to_contain_text("Copied to clipboard")
    # Ensure toast sits on top layer over modal backdrop (hit-test center of toast).
    topmost = page.evaluate("""() => {
      const r = document.getElementById('toast').getBoundingClientRect();
      const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return el && el.id;
    }""")
    assert topmost == "toast"
