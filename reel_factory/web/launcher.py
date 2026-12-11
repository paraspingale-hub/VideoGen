"""Mac launcher and independently managed dashboard service."""

import os
import plistlib
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import httpx
import typer

from ..config import STATE
from ..store import worker_lock
from .service import APP_ID, DashboardError, WorkerController

app = typer.Typer(help="Open and manage the local Backbench Bytes dashboard.")
LABEL = "local.backbench-bytes.dashboard"
URL = "http://127.0.0.1:8766"


def healthy(url=URL):
    try:
        response = httpx.get(url + "/api/health", timeout=1, trust_env=False)
        return response.is_success and response.json().get("app") == APP_ID
    except (httpx.HTTPError, ValueError):
        return False


def plist_path():
    return Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")


def start_installed():
    domain = f"gui/{os.getuid()}"
    result = subprocess.run(["launchctl", "print", f"{domain}/{LABEL}"], capture_output=True)
    if result.returncode:
        if not plist_path().exists():
            raise typer.BadParameter("Install the dashboard first: reel-factory dashboard install")
        subprocess.run(["launchctl", "bootstrap", domain, str(plist_path())], check=True, capture_output=True)
    subprocess.run(["launchctl", "kickstart", f"{domain}/{LABEL}"], check=True, capture_output=True)


@app.command()
def serve(port: int = typer.Option(8766, min=1024, max=65535)):
    """Serve the dashboard locally; production keeps running in its own worker."""
    import uvicorn

    from .app import create_app

    uvicorn.run(create_app(port=port), host="127.0.0.1", port=port, access_log=False)


@app.command("open")
def open_dashboard():
    """Open the installed dashboard without a Terminal window."""
    if not healthy():
        try:
            response = httpx.get(URL + "/api/health", timeout=1, trust_env=False)
            if response.status_code:
                raise typer.BadParameter("Port 8766 is being used by another application.")
        except httpx.RequestError:
            pass
        start_installed()
        for _ in range(15):
            if healthy():
                break
            time.sleep(0.5)
        else:
            raise typer.BadParameter(
                "The dashboard did not start. Check its log in the runtime state folder."
            )
    subprocess.run(["open", URL], check=True)
    typer.echo("Backbench Bytes opened in your browser.")


def make_launcher(runtime):
    target = Path.home() / "Desktop/Backbench Bytes.app"
    if target.exists():
        metadata = target / "Contents/Info.plist"
        if not metadata.exists() or plistlib.loads(metadata.read_bytes()).get("CFBundleIdentifier") != LABEL:
            raise typer.BadParameter(
                "A different Backbench Bytes.app already exists on the Desktop; it was preserved."
            )
    command = shlex.quote(str(runtime / ".venv/bin/reel-factory")) + " dashboard open"
    literal = '"' + command.replace("\\", "\\\\").replace('"', '\\"') + '"'
    script = "on run\n  do shell script " + literal + "\nend run\n"
    with tempfile.TemporaryDirectory(prefix="bb-launcher-") as temporary:
        source, built = Path(temporary) / "launch.applescript", Path(temporary) / "Backbench Bytes.app"
        source.write_text(script)
        subprocess.run(["osacompile", "-o", str(built), str(source)], check=True, capture_output=True)
        info = built / "Contents/Info.plist"
        properties = plistlib.loads(info.read_bytes())
        properties.update(CFBundleIdentifier=LABEL, CFBundleDisplayName="Backbench Bytes", LSUIElement=True)
        info.write_bytes(plistlib.dumps(properties))
        if target.exists():
            backup = STATE / ("dashboard-launcher-backup-" + str(time.time_ns()) + ".app")
            shutil.move(target, backup)
        shutil.copytree(built, target)
    # Locally signed; no developer account or paid signing service is involved.
    subprocess.run(
        ["codesign", "--force", "--deep", "--sign", "-", str(target)], check=True, capture_output=True
    )
    return target


@app.command()
def install():
    """Deploy assets and install a local service and Desktop shortcut."""
    from ..deployment import prepare_runtime

    domain = f"gui/{os.getuid()}"
    with worker_lock():
        subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
        runtime = prepare_runtime()
        target = plist_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        config = {
            "Label": LABEL,
            "ProgramArguments": [str(runtime / ".venv/bin/reel-factory"), "dashboard", "serve"],
            "WorkingDirectory": str(runtime),
            "RunAtLoad": True,
            "KeepAlive": True,
            "ThrottleInterval": 10,
            "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},
            "StandardOutPath": str(runtime / "state/dashboard.log"),
            "StandardErrorPath": str(runtime / "state/dashboard-error.log"),
        }
        target.write_bytes(plistlib.dumps(config))
        target.chmod(0o600)
        for filename in ("dashboard.log", "dashboard-error.log"):
            path = runtime / "state" / filename
            path.touch(mode=0o600, exist_ok=True)
            path.chmod(0o600)
        shortcut = make_launcher(runtime)
        subprocess.run(["launchctl", "bootstrap", domain, str(target)], check=True, capture_output=True)
    # A scheduled poll may have met the install lock. Recheck after releasing it.
    try:
        WorkerController(runtime / "state", runtime).kick()
    except DashboardError:
        pass  # An unconfigured worker is reported by the dashboard; its data is retained.
    typer.echo(f"Dashboard installed. Double-click {shortcut}")


@app.command()
def remove():
    """Remove only the dashboard service and shortcut; retain data and the production worker."""
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
    if plist_path().exists():
        STATE.mkdir(parents=True, exist_ok=True)
        shutil.move(plist_path(), STATE / (LABEL + ".removed.plist"))
    target = Path.home() / "Desktop/Backbench Bytes.app"
    if target.exists():
        info = target / "Contents/Info.plist"
        if info.exists() and plistlib.loads(info.read_bytes()).get("CFBundleIdentifier") == LABEL:
            shutil.move(target, STATE / ("dashboard-launcher-removed-" + str(time.time_ns()) + ".app"))
    typer.echo("Dashboard removed. The production worker and all reels are retained.")
