import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
STATE = Path(os.environ.get("REEL_FACTORY_STATE_DIR", str(ROOT / "state"))).expanduser().resolve()
OUTPUT = Path(os.environ.get("REEL_FACTORY_OUTPUT_DIR", str(ROOT / "output"))).expanduser().resolve()
RENDERER = ROOT / "renderer"


def setting(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def init_dirs():
    for path in (STATE, OUTPUT, RENDERER / "public" / "jobs"):
        path.mkdir(parents=True, exist_ok=True)


def credentials():
    # Keys share a quota group unless the owner explicitly identifies distinct projects.
    enabled = list(
        dict.fromkeys(value.strip() for value in setting("GEMINI_ENABLED_SLOTS", "1,2,3,4").split(","))
    )
    return [
        (setting(f"GEMINI_PROJECT_{i}", "shared"), setting(f"GEMINI_API_KEY_{i}"))
        for i in enabled
        if i in {"1", "2", "3", "4"} and setting(f"GEMINI_API_KEY_{i}")
    ]
