"""Narrow-scope Google integration. Never shares output publicly or replaces existing tabs."""

import hashlib
import json
import mimetypes
import os
import tempfile
import time
import uuid
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from .config import STATE, setting
from .store import dump_json, read_json

SCOPE = "https://www.googleapis.com/auth/drive.file"
HEADERS = {
    "Topics": [
        "input_id",
        "topic",
        "optional_notes",
        "optional_source_urls",
        "status",
        "created_at",
        "error",
    ],
    "Reels": ["reel_id", "topic", "title", "status", "drive_link", "local_path", "error"],
    "Metrics": [
        "reel_id",
        "snapshot_hours",
        "views",
        "reach",
        "average_watch_seconds",
        "shares",
        "saves",
        "follows",
    ],
}


class NeedsAuth(RuntimeError):
    pass


def save_credentials(creds):
    """Replace tokens atomically with private permissions from creation onward."""
    STATE.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".google-token-", dir=STATE)
    try:
        with os.fdopen(descriptor, "w") as handle:
            handle.write(creds.to_json())
        os.replace(temporary, STATE / "google-token.json")
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def clients():
    path = STATE / "google-token.json"
    if not path.exists():
        raise NeedsAuth("Run reel-factory google-setup and authorize your Google account")
    try:
        creds = Credentials.from_authorized_user_file(str(path), [SCOPE])
        if not creds.valid:
            if not creds.refresh_token:
                raise NeedsAuth("Google refresh token is missing")
            creds.refresh(Request())
            save_credentials(creds)
        return build("drive", "v3", credentials=creds, cache_discovery=False), build(
            "sheets", "v4", credentials=creds, cache_discovery=False
        )
    except Exception as exc:
        raise NeedsAuth("Google authorization needs renewal; run google-setup") from exc


def execute(request):
    for attempt in range(3):
        try:
            return request.execute()
        except HttpError as exc:
            if exc.resp.status in (401, 403):
                raise NeedsAuth(
                    f"Google access denied (HTTP {exc.resp.status}); verify account, API and selected files"
                ) from exc
            if exc.resp.status not in (429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f"Google request failed (HTTP {exc.resp.status})") from exc
            time.sleep(2**attempt)


def destinations():
    configured = STATE / "google-destinations.json"
    if configured.exists():
        return read_json(configured)
    return {
        "folder": setting("GOOGLE_DRIVE_FOLDER_ID", "1AUlzUaMBRbvWxzv4v6SOOHPP93kUkchF"),
        "sheet": setting("GOOGLE_SHEET_ID", "10uDAVRKzjEeKYddmIU-EPf0PVfLUdTxYeAKSpXqfwY0"),
    }


def sheet_values(sheets, tab):
    return execute(
        sheets.spreadsheets().values().get(spreadsheetId=destinations()["sheet"], range=f"'{tab}'!A:Z")
    ).get("values", [])


def write_values(sheets, range_name, values):
    return execute(
        sheets.spreadsheets()
        .values()
        .update(
            spreadsheetId=destinations()["sheet"],
            range=range_name,
            valueInputOption="RAW",
            body={"values": values},
        )
    )


def initialize():
    drive, sheets = clients()
    dest = destinations()
    folder = execute(drive.files().get(fileId=dest["folder"], fields="id,mimeType,capabilities"))
    if folder["mimeType"] != "application/vnd.google-apps.folder" or not folder.get("capabilities", {}).get(
        "canAddChildren"
    ):
        raise NeedsAuth("Selected Drive folder is not writable")
    meta = execute(sheets.spreadsheets().get(spreadsheetId=dest["sheet"]))
    tabs = {s["properties"]["title"] for s in meta.get("sheets", [])}
    missing = [title for title in HEADERS if title not in tabs]
    if missing:
        execute(
            sheets.spreadsheets().batchUpdate(
                spreadsheetId=dest["sheet"],
                body={"requests": [{"addSheet": {"properties": {"title": title}}} for title in missing]},
            )
        )
    for tab, headers in HEADERS.items():
        rows = sheet_values(sheets, tab)
        if not rows:
            write_values(sheets, f"'{tab}'!A1", [headers])
        elif rows[0][: len(headers)] != headers:
            raise ValueError(f"Existing {tab} tab has different headers; nothing overwritten")
    return dest


def intake():
    _, sheets = clients()
    rows = sheet_values(sheets, "Topics")
    result = []
    for row_number, row in enumerate(rows[1:], start=2):
        row = row + [""] * (7 - len(row))
        if not row[1].strip():
            continue
        if not row[0]:
            row[0] = uuid.uuid4().hex[:12]
            write_values(sheets, f"'Topics'!A{row_number}", [[row[0]]])
        result.append(
            {
                "id": row[0],
                "topic": row[1],
                "notes": row[2],
                "urls": [u.strip() for u in row[3].replace("\n", ",").split(",") if u.strip()],
                "status": row[4].strip(),
            }
        )
    return result


def sync_status(db):
    _, sheets = clients()
    rows = sheet_values(sheets, "Topics")
    for number, row in enumerate(rows[1:], 2):
        if not row:
            continue
        item = db.execute("SELECT status,error,created_at FROM inputs WHERE id=?", (row[0],)).fetchone()
        if item:
            if (
                len(row) > 4
                and row[4].strip() == "Retry"
                and item["status"] in ("Failed", "PartialFailed", "NeedsSources")
            ):
                continue
            created_at = row[5] if len(row) > 5 and row[5] else item["created_at"].replace(" ", "T") + "Z"
            values = [item["status"], created_at, item["error"] or ""]
            if (row + [""] * 7)[4:7] != values:
                write_values(sheets, f"'Topics'!E{number}", [values])
    existing = {row[0]: (i, row) for i, row in enumerate(sheet_values(sheets, "Reels")[1:], 2) if row}
    for job in db.execute("SELECT * FROM jobs ORDER BY id"):
        spec = json.loads(job["spec"])
        directory = Path(job["output_dir"]) if job["output_dir"] else None
        delivery = (
            read_json(directory / "delivery.json")
            if directory and (directory / "delivery.json").exists()
            else {}
        )
        values = [
            job["id"],
            spec["topic"],
            spec["title"],
            job["status"],
            delivery.get("link", ""),
            job["output_dir"] or "",
            job["error"] or "",
        ]
        if job["id"] in existing:
            number, row = existing[job["id"]]
            if (row + [""] * 7)[:7] != values:
                write_values(sheets, f"'Reels'!A{number}", [values])
        else:
            execute(
                sheets.spreadsheets()
                .values()
                .append(
                    spreadsheetId=destinations()["sheet"],
                    range="'Reels'!A:G",
                    valueInputOption="RAW",
                    body={"values": [values]},
                )
            )


def find_or_create_folder(drive, parent, tag, name):
    found = execute(
        drive.files().list(
            q=f"'{parent}' in parents and trashed=false and appProperties has {{key='bb_tag' and value='{tag}'}}",
            fields="files(id,name)",
        )
    )["files"]
    if found:
        return found[0]["id"]
    return execute(
        drive.files().create(
            body={
                "name": name,
                "mimeType": "application/vnd.google-apps.folder",
                "parents": [parent],
                "appProperties": {"bb_tag": tag},
            },
            fields="id",
        )
    )["id"]


def upload(directory, job_id, day):
    drive, _ = clients()
    parent = destinations()["folder"]
    for i, part in enumerate(day.split("-")):
        parent = find_or_create_folder(drive, parent, "-".join(day.split("-")[: i + 1]), part)
    folder = find_or_create_folder(drive, parent, job_id, job_id)
    names = [f["name"] for f in read_json(directory / "manifest.json")["files"]] + ["manifest.json"]
    existing = {
        f["name"]: f
        for f in execute(
            drive.files().list(
                q=f"'{folder}' in parents and trashed=false",
                fields="files(id,name,md5Checksum)",
                pageSize=100,
            )
        )["files"]
    }
    uploaded = []
    for name in names:
        path = directory / name
        md5 = hashlib.md5(path.read_bytes()).hexdigest()
        old = existing.get(name)
        if old and old.get("md5Checksum") == md5:
            info = old
        else:
            media = MediaFileUpload(
                str(path),
                mimetype=mimetypes.guess_type(name)[0] or "application/octet-stream",
                resumable=True,
            )
            request = (
                drive.files().update(fileId=old["id"], media_body=media, fields="id,name,md5Checksum")
                if old
                else drive.files().create(
                    body={"name": name, "parents": [folder]}, media_body=media, fields="id,name,md5Checksum"
                )
            )
            info = execute(request)
        if info.get("md5Checksum") != md5:
            raise RuntimeError(f"Drive checksum verification failed for {name}")
        uploaded.append(info)
    result = {
        "folder_id": folder,
        "link": f"https://drive.google.com/drive/folders/{folder}",
        "files": uploaded,
    }
    dump_json(directory / "delivery.json", result)
    return result
