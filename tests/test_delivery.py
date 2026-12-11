import hashlib
import json
from pathlib import Path

from reel_factory import google, pipeline
from reel_factory.store import dump_json, today


class Request:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


def test_upload_reuses_verified_files_and_writes_manifest_last(tmp_path, monkeypatch):
    (tmp_path / "final.mp4").write_bytes(b"rendered reel")
    dump_json(tmp_path / "manifest.json", {"files": [{"name": "final.mp4"}]})
    writes = []
    cloud = {}

    class Files:
        def list(self, **kwargs):
            return Request({"files": list(cloud.values())})

        def create(self, body, media_body, **kwargs):
            path = Path(media_body._filename)
            info = {
                "id": body["name"],
                "name": body["name"],
                "md5Checksum": hashlib.md5(path.read_bytes()).hexdigest(),
            }
            cloud[body["name"]] = info
            writes.append(body["name"])
            return Request(info)

        def update(self, **kwargs):
            raise AssertionError("Unchanged files must not upload again")

    class Drive:
        def files(self):
            return Files()

    monkeypatch.setattr(google, "clients", lambda: (Drive(), None))
    monkeypatch.setattr(google, "destinations", lambda: {"folder": "root"})
    monkeypatch.setattr(google, "find_or_create_folder", lambda *a: "reel-folder")
    google.upload(tmp_path, "job", "2026-12-05")
    google.upload(tmp_path, "job", "2026-12-05")
    assert writes == ["final.mp4", "manifest.json"]
    assert json.loads((tmp_path / "delivery.json").read_text())["folder_id"] == "reel-folder"


def test_daily_limit_and_repeated_poll_do_not_redeliver(tmp_path, monkeypatch):
    from reel_factory import store

    monkeypatch.setattr(store, "STATE", tmp_path)
    monkeypatch.setattr(google, "initialize", lambda: None)
    monkeypatch.setattr(google, "intake", lambda: [])
    monkeypatch.setattr(google, "sync_status", lambda db: None)
    delivered = []
    with store.connect() as db:
        for i in range(6):
            db.execute(
                "INSERT INTO jobs(id,input_id,spec,fingerprint) VALUES (?,?,?,?)",
                (str(i), "input", "{}", str(i)),
            )
        db.commit()

        def process(db, job_id, **kwargs):
            delivered.append(job_id)
            store.update(db, job_id, "Ready", ready_day=today())

        monkeypatch.setattr(pipeline, "process", process)
        pipeline.worker_once(db)
        pipeline.worker_once(db)
        assert len(delivered) == 4
        assert len(set(delivered)) == 4


def test_full_daily_capacity_does_not_request_more_writing(tmp_path, monkeypatch):
    from reel_factory import store

    monkeypatch.setattr(store, "STATE", tmp_path)
    monkeypatch.setattr(google, "initialize", lambda: None)
    monkeypatch.setattr(google, "sync_status", lambda db: None)

    def no_intake():
        raise AssertionError("Do not plan additional topics after the daily limit")

    monkeypatch.setattr(google, "intake", no_intake)
    with store.connect() as db:
        for i in range(4):
            db.execute(
                "INSERT INTO jobs(id,input_id,spec,fingerprint,status,ready_day) VALUES (?,?,?,?,?,?)",
                (str(i), "input", "{}", str(i), "Ready", today()),
            )
        db.commit()
        pipeline.worker_once(db)


def test_archived_references_are_not_delivered(tmp_path, monkeypatch):
    from reel_factory import store

    monkeypatch.setattr(store, "STATE", tmp_path)
    monkeypatch.setattr(google, "initialize", lambda: None)
    monkeypatch.setattr(google, "intake", lambda: [])
    monkeypatch.setattr(google, "sync_status", lambda db: None)

    attempted = []

    def no_delivery(*args, **kwargs):
        attempted.append(args[1])

    monkeypatch.setattr(pipeline, "process", no_delivery)
    with store.connect() as db:
        db.execute(
            "INSERT INTO jobs(id,input_id,spec,fingerprint,status) VALUES (?,?,?,?,?)",
            ("reference", "input", "{}", "reference", "Archived"),
        )
        db.commit()
        pipeline.worker_once(db)
        assert db.execute("SELECT status FROM jobs").fetchone()[0] == "Archived"
        assert attempted == []


def test_partial_batch_failure_is_visible_and_retry_only_processes_failed_reels(tmp_path, monkeypatch):
    from reel_factory import store

    monkeypatch.setattr(store, "STATE", tmp_path)
    monkeypatch.setattr(google, "initialize", lambda: None)
    monkeypatch.setattr(google, "sync_status", lambda db: None)
    monkeypatch.setattr(google, "intake", lambda: [])
    with store.connect() as db:
        db.execute("INSERT INTO inputs(id,topic,payload) VALUES ('input','Redis','{}')")
        for job_id, status in (("done", "Ready"), ("broken", "Failed")):
            db.execute(
                "INSERT INTO jobs(id,input_id,spec,fingerprint,status,error) VALUES (?,?,?,?,?,?)",
                (
                    job_id,
                    "input",
                    "{}",
                    job_id,
                    status,
                    "Duration repair failed" if status == "Failed" else None,
                ),
            )
        db.commit()
        pipeline.worker_once(db)
        item = db.execute("SELECT * FROM inputs").fetchone()
        assert item["status"] == "PartialFailed"
        assert "Retry" in item["error"] and "broken" in item["error"]

        monkeypatch.setattr(
            google,
            "intake",
            lambda: [{"id": "input", "topic": "Redis", "status": "Retry", "notes": "", "urls": []}],
        )
        attempted = []

        def process(db, job_id, **kwargs):
            attempted.append(job_id)
            store.update(db, job_id, "Ready", ready_day=today())

        monkeypatch.setattr(pipeline, "process", process)
        pipeline.worker_once(db)
        pipeline.worker_once(db)
        assert attempted == ["broken"]
        item = db.execute("SELECT * FROM inputs").fetchone()
        assert item["status"] == "Ready" and item["error"] is None
