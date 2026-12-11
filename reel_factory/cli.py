import importlib.util
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from .config import OUTPUT, RENDERER, ROOT, STATE, credentials, init_dirs, setting
from .media import probe, synthesize
from .pipeline import process, queue_batch, worker_once
from .store import connect, dump_json, worker_lock
from .web.launcher import app as dashboard_app

app = typer.Typer(help="Backbench Bytes — input topic → finished educational reels", no_args_is_help=True)
app.add_typer(dashboard_app, name="dashboard")
console = Console()


@app.command()
def init_config():
    """Create a private local credential template without overwriting existing settings."""
    path = ROOT / ".env"
    if path.exists():
        console.print("Existing .env preserved.")
        return
    path.write_text((ROOT / ".env.example").read_text())
    path.chmod(0o600)
    console.print(f"Private configuration created: {path}")


@app.command()
def doctor():
    """Inspect readiness without showing any credential values."""
    init_dirs()
    checks = {
        "Python 3.12": sys.version_info[:2] == (3, 12),
        "FFmpeg": bool(shutil.which("ffmpeg")),
        "FFprobe": bool(shutil.which("ffprobe")),
        "Node": bool(shutil.which("node")),
        "Renderer dependencies": (RENDERER / "node_modules" / "remotion").exists(),
        "Kokoro": importlib.util.find_spec("kokoro") is not None,
        "Speech verification": importlib.util.find_spec("faster_whisper") is not None,
        "Gemini keys": bool(credentials()),
        "Google token": (STATE / "google-token.json").exists(),
        "Disk reserve": shutil.disk_usage(ROOT).free >= float(setting("MIN_FREE_GB", "10")) * 1e9,
    }
    for name, okay in checks.items():
        console.print(f"{'[green]OK[/green]' if okay else '[yellow]MISSING[/yellow]'}  {name}")
    console.print(f"Project: {ROOT}\nOutputs: {OUTPUT}")


@app.command()
def generate(
    topic: str = typer.Option("Exploratory Data Analysis"),
    count: int = typer.Option(4, min=1, max=4),
    seed_eda: bool = False,
    voice: str = "auto",
    upload: bool = False,
):
    """Produce a batch. --seed-eda uses curated EDA scripts without an LLM request."""
    with worker_lock(), connect() as db:
        jobs = queue_batch(db, topic, count, seed_eda, input_id="eda-seed-v1" if seed_eda else None)
        failed = []
        for job in jobs:
            console.print(f"[cyan]Producing {job}[/cyan]")
            try:
                result = process(db, job, provider=voice, upload=upload)
                console.print(f"[green]Finished:[/green] {result}")
            except Exception as exc:
                console.print(f"[red]{job}: {exc}[/red]")
                failed.append(job)
        if failed:
            raise typer.Exit(1)


@app.command()
def revise(input_id: str, render_local: bool = False):
    """Create the four EDA story revisions; optionally render locally without using delivery capacity."""
    from . import google
    from .pipeline import summarize_inputs
    from .revisions import queue_eda_revision, sync_revision_row

    with worker_lock(), connect() as db:
        revision_id, jobs = queue_eda_revision(db, input_id)
        sync_revision_row(db, revision_id)
        failed = []
        if render_local:
            for job in jobs:
                console.print(f"[cyan]Producing {job}[/cyan]")
                try:
                    console.print(str(process(db, job, provider=setting("VOICE_PROVIDER", "kokoro"))))
                except Exception as exc:
                    console.print(f"[red]{job}: {exc}[/red]")
                    failed.append(job)
        summarize_inputs(db)
        google.sync_status(db)
        console.print(f"Revision batch: {revision_id}. Normal worker delivery respects the daily allowance.")
        if failed:
            raise typer.Exit(1)


@app.command()
def retry(job_id: str, voice: str = "auto", upload: bool = False):
    """Retry a job, reusing completed audio and validated final artifacts."""
    with worker_lock(), connect() as db:
        console.print(str(process(db, job_id, provider=voice, upload=upload)))


@app.command()
def status():
    table = Table("Reel", "Status", "Title", "Error")
    with connect() as db:
        for job in db.execute("SELECT * FROM jobs ORDER BY id"):
            table.add_row(job["id"], job["status"], json.loads(job["spec"])["title"], job["error"] or "")
    console.print(table)


@app.command()
def worker(once: bool = False):
    """Poll Google Sheets. Stops this cycle safely when authorization is unavailable."""
    with worker_lock(), connect() as db:
        while True:
            try:
                worker_once(db)
            except Exception as exc:
                console.print(f"[yellow]Worker needs attention: {exc}[/yellow]")
                if once:
                    raise typer.Exit(1)
            if once:
                return
            time.sleep(int(setting("POLL_SECONDS", "300")))


@app.command()
def verify(remaster: bool = False):
    """Recheck existing final packages, optionally correcting audio without rerendering video."""
    from .media import finalize
    from .models import ReelSpec, RenderSpec
    from .quality import manifest, validate_export
    from .store import read_json, update

    failed = []
    with worker_lock(), connect() as db:
        for job in db.execute(
            "SELECT * FROM jobs WHERE output_dir IS NOT NULL AND status!='Archived'"
        ).fetchall():
            directory = Path(job["output_dir"])
            if not (directory / "picture.mp4").exists():
                continue
            spec = ReelSpec.model_validate_json(job["spec"])
            render = RenderSpec.model_validate(read_json(directory / "render-spec.json"))
            voice = read_json(directory / "timing.json")["voice"]
            previous_manifest = (
                (directory / "manifest.json").read_bytes() if (directory / "manifest.json").exists() else None
            )
            if remaster:
                finalize(directory)
            report = validate_export(directory, render, voice)
            if report["passed"]:
                manifest(directory, spec, report)
                unchanged_delivery = (
                    job["status"] == "Ready"
                    and not remaster
                    and previous_manifest == (directory / "manifest.json").read_bytes()
                )
                if not unchanged_delivery:
                    update(db, job["id"], "LocalReady")
            else:
                failed.append(job["id"])
                update(db, job["id"], "Failed", "QA checks failed; inspect qa-report.json")
            console.print(
                f"{job['id']}: {'PASS' if report['passed'] else 'FAIL'} ({report['duration_seconds']:.2f}s)"
            )
    if failed:
        raise typer.Exit(1)


@app.command()
def google_setup():
    """Authorize Google and select the existing destinations in the browser."""
    from .setup_google import setup

    setup()


@app.command()
def schedule(install: bool = False, remove: bool = False):
    """Install/remove only this project's macOS LaunchAgent."""
    if install == remove:
        raise typer.BadParameter("Choose --install or --remove")
    init_dirs()
    label = "local.backbench-bytes.worker"
    target = Path.home() / "Library" / "LaunchAgents" / f"{label}.plist"
    domain = f"gui/{os.getuid()}"
    if remove:
        subprocess.run(["launchctl", "bootout", f"{domain}/{label}"], capture_output=True)
        if target.exists():
            target.rename(STATE / f"{label}.removed.plist")
        console.print("Scheduler removed; plist retained in state/.")
        return
    if not (STATE / "google-token.json").exists():
        raise typer.BadParameter("Complete google-setup before installing the scheduler")
    from .deployment import prepare_runtime

    subprocess.run(["launchctl", "bootout", f"{domain}/{label}"], capture_output=True)
    runtime = prepare_runtime()
    runtime_state = runtime / "state"
    target.parent.mkdir(parents=True, exist_ok=True)
    config = {
        "Label": label,
        "ProgramArguments": [str(runtime / ".venv/bin/reel-factory"), "worker", "--once"],
        "WorkingDirectory": str(runtime),
        "StartInterval": int(setting("POLL_SECONDS", "300")),
        "RunAtLoad": True,
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},
        "StandardOutPath": str(runtime_state / "worker.log"),
        "StandardErrorPath": str(runtime_state / "worker-error.log"),
    }
    target.write_bytes(plistlib.dumps(config))
    target.chmod(0o600)
    subprocess.run(["launchctl", "bootstrap", domain, str(target)], check=True)
    console.print("Scheduler installed: runs every five minutes while logged in and awake.")


@app.command()
def benchmark(providers: str = "kokoro"):
    """Generate listening samples and measured runtime; never invent subjective ratings."""
    passages = [
        "Your dataset has empty cells. Filling every blank with zero? Your average just got a fake villain.",
        "What does E D A stand for? Exploratory data analysis. Meet your data before your model.",
        "The mean is eighty five. Replace the missing score with zero, and it becomes fifty six point seven.",
        "S Q L, NumPy, Redis, and Big O. Technical words should sound clear, even before an exam.",
        "Correlation is a clue. It does not prove causation. Save for interviews.",
    ]
    results = []
    for provider in providers.split(","):
        for i, text in enumerate(passages):
            path = STATE / "benchmark" / provider / f"sample-{i + 1}.wav"
            path.parent.mkdir(parents=True, exist_ok=True)
            start = time.monotonic()
            try:
                synthesize(text, path, provider)
                results.append(
                    {
                        "provider": provider,
                        "sample": i + 1,
                        "seconds": time.monotonic() - start,
                        "audio_duration": float(probe(path)["format"]["duration"]),
                        "path": str(path),
                    }
                )
            except Exception as exc:
                results.append({"provider": provider, "sample": i + 1, "error": type(exc).__name__})
    dump_json(STATE / "benchmark/results.json", results)
    console.print(results)


@app.command()
def draft(topic: str = "Exploratory Data Analysis", count: int = typer.Option(1, min=1, max=4)):
    """Exercise live research and model writing without rendering or queuing production jobs."""
    from .content import produce

    init_dirs()
    with worker_lock():
        result = produce(topic, count)
    dump_json(STATE / "draft-batch.json", result.model_dump())
    console.print(f"Validated {len(result.reels)} live model drafts: {STATE / 'draft-batch.json'}")


@app.command()
def performance():
    """Compute measured ratios from the Metrics tab; do not infer unavailable metrics."""
    from .google import clients, sheet_values

    _, sheets = clients()
    rows = sheet_values(sheets, "Metrics")
    results = []
    for row in rows[1:]:
        data = dict(zip(rows[0], row))
        reach = float(data.get("reach") or 0)
        results.append(
            {
                **data,
                "shares_per_reach": float(data.get("shares") or 0) / reach if reach else None,
                "saves_per_reach": float(data.get("saves") or 0) / reach if reach else None,
            }
        )
    dump_json(STATE / "performance.json", results)
    console.print(results)


if __name__ == "__main__":
    app()
