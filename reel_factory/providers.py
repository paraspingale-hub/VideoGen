"""Quota-aware Gemini REST client and bounded Ollama fallback. Secrets stay in headers."""

import json
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from .config import credentials, setting
from .store import connect


class ProviderUnavailable(RuntimeError):
    pass


def cool_down(project, daily=False):
    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    until = (
        (now + timedelta(days=1)).replace(hour=0, minute=0, second=2).timestamp()
        if daily
        else time.time() + 65
    )
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO quota VALUES (?,?)", (project, until))


def gemini(payload, model, *, interactions=False):
    errors = []
    deadline = time.monotonic() + float(setting("GEMINI_TOTAL_TIMEOUT_SECONDS", "240"))
    for project, key in credentials():
        with connect() as db:
            cooldown = db.execute("SELECT until FROM quota WHERE project=?", (project,)).fetchone()
        if cooldown and cooldown[0] > time.time():
            continue
        for attempt in range(3):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProviderUnavailable("Gemini exceeded its total request time budget")
            try:
                endpoint = "interactions" if interactions else f"models/{model}:generateContent"
                headers = {"x-goog-api-key": key}
                if interactions:
                    headers["Api-Revision"] = "2026-05-20"
                r = httpx.post(
                    f"https://generativelanguage.googleapis.com/v1beta/{endpoint}",
                    headers=headers,
                    json=payload,
                    timeout=min(remaining, float(setting("GEMINI_REQUEST_TIMEOUT_SECONDS", "180"))),
                )
            except httpx.TransportError:
                if attempt < 2:
                    time.sleep(2**attempt)
                    continue
                errors.append("Gemini transport failure")
                break
            if r.status_code == 429:
                cool_down(project, daily="perday" in r.text.lower() or "daily" in r.text.lower())
                errors.append("Gemini quota unavailable")
                break
            if r.status_code >= 500 and attempt < 2:
                time.sleep(2**attempt)
                continue
            if r.is_success:
                return r.json()
            errors.append(f"Gemini HTTP {r.status_code}")
            break
    raise ProviderUnavailable("; ".join(errors) or "No configured Gemini credentials with available quota")


def generate_json(prompt, schema, *, local_only=False, max_tokens=6000):
    if not local_only:
        models = list(
            dict.fromkeys(
                [
                    setting("GEMINI_MODEL", "gemini-3.5-flash-lite"),
                    *setting("GEMINI_FALLBACK_MODELS", "gemini-3.8-flash").split(","),
                ]
            )
        )
        for model in (name.strip() for name in models if name.strip()):
            started = time.monotonic()
            try:
                data = gemini(
                    {
                        "model": model,
                        "input": prompt,
                        "store": False,
                        "response_format": {
                            "type": "text",
                            "mime_type": "application/json",
                            "schema": schema,
                        },
                        "generation_config": {"max_output_tokens": max_tokens, "thinking_level": "low"},
                    },
                    model,
                    interactions=True,
                )
                if data.get("status") != "completed":
                    raise ProviderUnavailable("Gemini did not complete the structured response")
                output = "".join(
                    part["text"]
                    for step in data.get("steps", [])
                    if step.get("type") == "model_output"
                    for part in step.get("content", [])
                    if part.get("type") == "text"
                )
                result = json.loads(output)
                print(
                    f"  {model} completed structured response in {time.monotonic() - started:.1f}s.",
                    flush=True,
                )
                return result
            except (ProviderUnavailable, KeyError, IndexError, ValueError) as exc:
                reason = str(exc) if isinstance(exc, ProviderUnavailable) else type(exc).__name__
                print(f"  {model} unavailable: {reason}. Trying next text fallback…", flush=True)
    try:
        started = time.monotonic()
        response_parts = []
        with httpx.stream(
            "POST",
            setting("OLLAMA_URL", "http://localhost:11434") + "/api/generate",
            json={
                "model": setting("OLLAMA_MODEL", "qwen3.5:9b"),
                "prompt": prompt,
                "format": schema,
                "stream": True,
                "think": False,
                "keep_alive": 0,
                "options": {"num_ctx": 16384, "num_predict": max_tokens},
            },
            timeout=float(setting("OLLAMA_TIMEOUT_SECONDS", "180")),
        ) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if time.monotonic() - started > float(setting("OLLAMA_TIMEOUT_SECONDS", "180")):
                    raise ProviderUnavailable(
                        "Local text generation exceeded its configured wall-time budget"
                    )
                if not line:
                    continue
                part = json.loads(line)
                if "error" in part:
                    raise ProviderUnavailable("Local model returned a generation error")
                response_parts.append(part.get("response", ""))
                if part.get("done_reason") == "length":
                    raise ProviderUnavailable(
                        "Local text output was truncated; use a capable configured Gemini model"
                    )
        return json.loads("".join(response_parts))
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise ProviderUnavailable("No text provider succeeded; configure Gemini or start Ollama") from exc
