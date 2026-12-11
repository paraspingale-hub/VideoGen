"""Install a private background runtime outside macOS protected Desktop folders."""

import shutil
import sqlite3
import subprocess
from pathlib import Path

from dotenv import set_key

from .config import OUTPUT, ROOT, STATE


def prepare_runtime():
    runtime = Path.home() / "Library/Application Support/Backbench Bytes/app"
    runtime.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    runtime.parent.chmod(0o700)
    runtime.mkdir(exist_ok=True, mode=0o700)
    runtime.chmod(0o700)
    if ROOT == runtime:
        return runtime
    for name in ("reel_factory", "skills"):
        shutil.copytree(
            ROOT / name,
            runtime / name,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"),
        )
    for name in (
        "pyproject.toml",
        "uv.lock",
        ".env",
        ".env.example",
        "README.md",
        "TESTING.md",
        "START_HERE.md",
        "IMPLEMENTATION.md",
        "STORY_IMPLEMENTATION.md",
    ):
        shutil.copy2(ROOT / name, runtime / name)
    renderer = runtime / "renderer"
    renderer.mkdir(exist_ok=True)
    for source in (ROOT / "renderer").iterdir():
        if source.is_file() and not source.name.endswith(".log"):
            shutil.copy2(source, renderer / source.name)
    shutil.copytree(ROOT / "renderer/src", renderer / "src", dirs_exist_ok=True)
    (renderer / "public/jobs").mkdir(parents=True, exist_ok=True)
    if not (renderer / "node_modules").exists():
        subprocess.run(
            ["cp", "-cR", str(ROOT / "renderer/node_modules"), str(renderer / "node_modules")], check=True
        )
    else:
        subprocess.run(["npm", "ci", "--ignore-scripts"], cwd=renderer, check=True)
    state, output = runtime / "state", runtime / "output"
    if not (state / "factory.sqlite3").exists():
        shutil.copytree(
            STATE,
            state,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("factory.sqlite3", "factory.sqlite3-wal", "factory.sqlite3-shm"),
        )
        shutil.copytree(OUTPUT, output, dirs_exist_ok=True)
        with sqlite3.connect(STATE / "factory.sqlite3") as original:
            with sqlite3.connect(state / "factory.sqlite3") as deployed:
                original.backup(deployed)
                for job_id, directory in deployed.execute("SELECT id,output_dir FROM jobs").fetchall():
                    if directory:
                        relative = Path(directory).relative_to(OUTPUT)
                        deployed.execute(
                            "UPDATE jobs SET output_dir=? WHERE id=?", (str(output / relative), job_id)
                        )
    state.chmod(0o700)
    for key, value in (("REEL_FACTORY_STATE_DIR", str(state)), ("REEL_FACTORY_OUTPUT_DIR", str(output))):
        set_key(runtime / ".env", key, value)
    (runtime / ".env").chmod(0o600)
    subprocess.run(
        [shutil.which("uv") or "uv", "sync", "--extra", "voice", "--project", str(runtime)], check=True
    )
    # Source commands share the deployed database and lock; the original data remains a backup.
    for key, value in (("REEL_FACTORY_STATE_DIR", str(state)), ("REEL_FACTORY_OUTPUT_DIR", str(output))):
        set_key(ROOT / ".env", key, value)
    (ROOT / ".env").chmod(0o600)
    return runtime
