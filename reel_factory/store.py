import fcntl
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import STATE, init_dirs


def today():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()


def connect():
    init_dirs()
    db = sqlite3.connect(STATE / "factory.sqlite3", timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS inputs(id TEXT PRIMARY KEY, topic TEXT NOT NULL,
      payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Queued', error TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, input_id TEXT NOT NULL,
      spec TEXT NOT NULL, fingerprint TEXT NOT NULL UNIQUE, status TEXT NOT NULL DEFAULT 'Queued',
      error TEXT, output_dir TEXT, local_day TEXT, ready_day TEXT,
      updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS quota(project TEXT PRIMARY KEY, until REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, job_id TEXT,
      status TEXT, detail TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    return db


@contextmanager
def worker_lock():
    init_dirs()
    with (STATE / "worker.lock").open("w") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("Another production worker is already running") from exc
        try:
            yield
        finally:
            fcntl.flock(file, fcntl.LOCK_UN)


def add_job(db, input_id, spec, index, *, revision_of=None, commit=True):
    canonical = f"{spec.topic.lower().strip()}|{spec.objective.lower().strip()}"
    if revision_of:
        canonical += f"|revision:{input_id}:{revision_of}"
    fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
    job_id = f"{input_id}-{index + 1:02d}"
    db.execute(
        "INSERT OR IGNORE INTO jobs(id,input_id,spec,fingerprint) VALUES (?,?,?,?)",
        (job_id, input_id, spec.model_dump_json(), fingerprint),
    )
    if commit:
        db.commit()
    return db.execute("SELECT * FROM jobs WHERE fingerprint=?", (fingerprint,)).fetchone()["id"]


def update(db, job_id, status, error=None, **fields):
    allowed = {"output_dir", "local_day", "ready_day", "spec"}
    if not set(fields) <= allowed:
        raise ValueError("Unsupported state field")
    values = {"status": status, "error": error, **fields}
    db.execute(
        "UPDATE jobs SET " + ",".join(f"{k}=?" for k in values) + ",updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (*values.values(), job_id),
    )
    db.execute("INSERT INTO events(job_id,status,detail) VALUES (?,?,?)", (job_id, status, error))
    db.commit()


def dump_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False))
    tmp.replace(path)


def read_json(path):
    return json.loads(path.read_text())
