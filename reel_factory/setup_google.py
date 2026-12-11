import json
import os
import re
import secrets
import tempfile
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from dotenv import set_key
from google_auth_oauthlib.flow import Flow

from .config import ROOT, STATE, init_dirs, setting
from .google import SCOPE, initialize, save_credentials
from .store import dump_json

GOOGLE_FIELDS = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_PICKER_API_KEY", "GOOGLE_APP_ID")


def save_google_settings(values, env_path):
    """Atomically store local credentials without logging or replacing other settings."""
    patterns = (
        r"[0-9]+-[A-Za-z0-9_-]+\.apps\.googleusercontent\.com",
        r"GOCSPX-[A-Za-z0-9_-]+",
        r"AIza[A-Za-z0-9_-]+",
        r"[0-9]+",
    )
    if set(values) != set(GOOGLE_FIELDS) or any(
        not isinstance(values[key], str) or not re.fullmatch(pattern, values[key])
        for key, pattern in zip(GOOGLE_FIELDS, patterns)
    ):
        raise ValueError("Enter all four valid Google credential fields")
    env_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".google-config-", dir=env_path.parent)
    try:
        with os.fdopen(descriptor, "w") as handle:
            handle.write(env_path.read_text() if env_path.exists() else "")
        for key in GOOGLE_FIELDS:
            set_key(temporary, key, values[key])
        os.chmod(temporary, 0o600)
        os.replace(temporary, env_path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    os.environ.update(values)


def configure_credentials(field_names=GOOGLE_FIELDS):
    """A loopback-only form keeps credentials out of commands, chat and URLs."""
    csrf = secrets.token_urlsafe(32)
    completed = False

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, body, status=200):
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy", "default-src 'none'; form-action 'self'; frame-ancestors 'none'"
            )
            self.end_headers()
            self.wfile.write(body.encode())

        def do_GET(self):
            if self.headers.get("Host") != "localhost:8765" or self.path != "/":
                return self.reply("Invalid request", 400)
            fields = "".join(
                f'<p><label>{key}<input name="{key}" type="password" required autocomplete="off"></label></p>'
                for key in field_names
            )
            self.reply(
                "<title>Local Google credentials</title><h1>Backbench Bytes: local credentials</h1>"
                "<p>Saved only to the private project .env on this Mac. No billing is enabled by this form.</p>"
                f'<form method="post" action="/credentials"><input type="hidden" name="csrf" value="{csrf}">'
                + fields
                + '<button type="submit">Save locally and connect Google</button></form>'
            )

        def do_POST(self):
            nonlocal completed
            if (
                self.headers.get("Host") != "localhost:8765"
                or self.headers.get("Origin") != "http://localhost:8765"
                or self.path != "/credentials"
            ):
                return self.reply("Invalid request", 403)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192:
                    raise ValueError("Invalid request size")
                fields = parse_qs(self.rfile.read(length).decode(), strict_parsing=True)
                if fields.pop("csrf", []) != [csrf] or any(len(v) != 1 for v in fields.values()):
                    return self.reply("Invalid request", 403)
                if set(fields) != set(field_names):
                    return self.reply("Invalid request", 400)
                values = {key: setting(key) for key in GOOGLE_FIELDS}
                values.update({key: value[0] for key, value in fields.items()})
                save_google_settings(values, ROOT / ".env")
            except (ValueError, UnicodeError):
                return self.reply("Invalid credential fields. Return and check all four values.", 400)
            completed = True
            self.reply(
                '<h1>Credentials saved privately</h1><p>Continue to authorization.</p><a href="/">Connect Google</a>'
            )

    server = HTTPServer(("127.0.0.1", 8765), Handler)
    server.timeout = 1
    print("Local credential setup: http://localhost:8765 — Ctrl+C to cancel", flush=True)
    webbrowser.open("http://localhost:8765")
    try:
        while not completed:
            server.handle_request()
    finally:
        server.server_close()


def setup():
    init_dirs()
    if any(not setting(key) for key in GOOGLE_FIELDS):
        configure_credentials()
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": setting("GOOGLE_CLIENT_ID"),
                "client_secret": setting("GOOGLE_CLIENT_SECRET"),
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost:8765/callback"],
            }
        },
        scopes=[SCOPE],
        redirect_uri="http://localhost:8765/callback",
    )
    auth_url, oauth_state = flow.authorization_url(access_type="offline", prompt="consent")
    setup_token = secrets.token_urlsafe(32)
    credentials = None
    completed = False

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass  # Never log OAuth codes, access tokens, or browser URLs.

        def reply(self, text, status=200):
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(text.encode())

        def do_GET(self):
            nonlocal credentials
            if self.headers.get("Host") not in ("localhost:8765", "127.0.0.1:8765"):
                return self.reply("Invalid host", 400)
            path = urlparse(self.path)
            if path.path == "/":
                return self.reply(
                    f'<h1>Backbench Bytes</h1><p>Connect Google, then choose the supplied Drive folder and spreadsheet.</p><a href="{auth_url}">Connect Google</a>'
                )
            if path.path == "/callback":
                query = parse_qs(path.query)
                if query.get("state", [""])[0] != oauth_state or "code" not in query:
                    return self.reply("Authorization state mismatch", 400)
                try:
                    flow.fetch_token(code=query["code"][0])
                    credentials = flow.credentials
                except Exception:
                    return self.reply("Google authorization failed. Restart setup and retry.", 400)
                return self.reply(
                    """<html><head><title>Choose destinations</title></head><body>
                <h1>Choose your reel destinations</h1><p>Select your existing Drive folder, then your existing spreadsheet.</p>
                <button onclick="pick(true)">1. Choose Drive folder</button><button onclick="pick(false)">2. Choose Sheet</button>
                <p id="status"></p><button onclick="save()">Finish connection</button>
                <script src="https://apis.google.com/js/api.js"></script><script>
                const config=CONFIG; let folder='',sheet='';
                function pick(isFolder){gapi.load('picker',()=>{
                  let view=new google.picker.DocsView(isFolder?google.picker.ViewId.FOLDERS:google.picker.ViewId.SPREADSHEETS);
                  if(isFolder)view.setIncludeFolders(true).setSelectFolderEnabled(true);
                  new google.picker.PickerBuilder().setAppId(config.app).setDeveloperKey(config.key).setOAuthToken(config.token)
                   .setOrigin(location.origin).addView(view).setCallback(data=>{
                    if(data.action===google.picker.Action.PICKED){if(isFolder)folder=data.docs[0].id;else sheet=data.docs[0].id;
                     document.getElementById('status').textContent='Folder: '+folder+' | Sheet: '+sheet;}
                   }).build().setVisible(true);
                });}
                async function save(){if(!folder||!sheet)return alert('Select both destinations first.');
                  const r=await fetch('/selected',{method:'POST',headers:{'Content-Type':'application/json','X-Setup-Token':config.csrf},body:JSON.stringify({folder,sheet})});
                  document.getElementById('status').textContent=await r.text();}
                </script></body></html>""".replace(
                        "CONFIG",
                        json.dumps(
                            {
                                "app": setting("GOOGLE_APP_ID"),
                                "key": setting("GOOGLE_PICKER_API_KEY"),
                                "token": credentials.token,
                                "csrf": setup_token,
                            }
                        ),
                    )
                )
            self.reply("Not found", 404)

        def do_POST(self):
            nonlocal completed
            if (
                self.path != "/selected"
                or self.headers.get("X-Setup-Token") != setup_token
                or credentials is None
            ):
                return self.reply("Invalid request", 403)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 4096:
                    raise ValueError("Oversized request")
                dest = json.loads(self.rfile.read(length))
                if set(dest) != {"folder", "sheet"} or any(
                    not isinstance(v, str) or not v.replace("-", "").replace("_", "").isalnum()
                    for v in dest.values()
                ):
                    raise ValueError("Invalid selected files")
                save_credentials(credentials)
                dump_json(STATE / "google-destinations.json", dest)
                initialize()
                completed = True
                self.reply("Connected. Topics, Reels, and Metrics are ready. You can close this window.")
            except Exception as exc:
                self.reply("Setup did not complete: " + str(exc), 400)

    server = HTTPServer(("127.0.0.1", 8765), Handler)
    server.timeout = 1
    print("Google setup: http://localhost:8765 — Ctrl+C to cancel", flush=True)
    webbrowser.open("http://localhost:8765")
    try:
        while not completed:
            server.handle_request()
    finally:
        server.server_close()
