import hashlib
import json
import re
from pathlib import Path

from rapidfuzz.distance import Levenshtein

from .media import export_captions, normalize, probe, run
from .profiles import MAX_SECONDS, MIN_SECONDS, STORY, pacing_checks
from .store import dump_json, read_json


def validate_export(directory, render, voice):
    voice = dict(voice)
    transcript = read_json(directory / "transcript.json")
    expected = normalize((directory / "script.txt").read_text())
    actual = normalize(transcript["text"])
    voice["word_error_rate"] = Levenshtein.distance(expected, actual) / max(1, len(expected))
    voice["word_error_rate_metric"] = "normalized-number-spellings"
    final = directory / "final.mp4"
    meta = probe(final)
    video = next((s for s in meta["streams"] if s["codec_type"] == "video"), {})
    audio = next((s for s in meta["streams"] if s["codec_type"] == "audio"), {})
    checks = {
        "duration": (MIN_SECONDS if render.pacing_profile == STORY else 40 / render.playback_speed)
        <= float(meta["format"]["duration"])
        <= (MAX_SECONDS if render.pacing_profile == STORY else 50 / render.playback_speed),
        "pace_sync": abs(
            float(meta["format"]["duration"]) - render.duration_frames / 30 / render.playback_speed
        )
        < 0.2,
        "export_captions": read_json(directory / "captions.json") == export_captions(render),
        "resolution": video.get("width") == 1080 and video.get("height") == 1920,
        "video_codec": video.get("codec_name") == "h264",
        "pixel_format": video.get("pix_fmt") == "yuv420p",
        "fps": video.get("r_frame_rate") == "30/1",
        "audio_codec": audio.get("codec_name") == "aac",
        "asr_match": voice["word_error_rate"] <= 0.22,
        "asr_audio_hash": transcript["audio_sha256"]
        == hashlib.sha256((directory / "voice.wav").read_bytes()).hexdigest(),
        "layout": read_json(directory / "layout-report.json")["passed"],
        "scene_timeline": sum(s.duration_frames for s in render.scenes) == render.duration_frames,
    }
    decoded = run(["ffmpeg", "-v", "error", "-i", final, "-f", "null", "-"])
    checks["full_decode"] = not decoded.stderr.strip()
    measured = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            final,
            "-af",
            "loudnorm=I=-16:TP=-1:LRA=9:print_format=json",
            "-f",
            "null",
            "-",
        ]
    )
    measurement = json.loads(re.search(r'\{\s*"input_i".*?\}', measured.stderr, re.S).group())
    checks["loudness"] = -18 <= float(measurement["input_i"]) <= -14
    checks["true_peak"] = float(measurement["input_tp"]) <= -0.8  # encoded AAC tolerance
    required = [
        "final.mp4",
        "thumbnail.png",
        "script.txt",
        "caption.txt",
        "storyboard.json",
        "sources.txt",
        "audio-license.json",
    ]
    checks["package"] = all((directory / name).is_file() for name in required)
    if render.pacing_profile == STORY:
        story_checks, wpm = pacing_checks(render, voice, len((directory / "script.txt").read_text().split()))
        checks.update(story_checks)
    report = {
        "passed": all(checks.values()),
        "checks": checks,
        "duration_seconds": float(meta["format"]["duration"]),
        "size_bytes": final.stat().st_size,
        "playback_speed": render.playback_speed,
        "audio": measurement,
        "voice": voice,
        "limitations": [
            "Automated screening cannot certify educational correctness or subjective voice quality.",
            "ASR alignment uses edit mapping; unmatched words have interpolated times.",
        ],
    }
    if render.pacing_profile == STORY:
        report.update(pacing_profile=STORY, speaking_wpm=round(wpm, 2))
    dump_json(directory / "qa-report.json", report)
    return report


def manifest(directory, spec, report):
    names = [
        "final.mp4",
        "thumbnail.png",
        "script.txt",
        "caption.txt",
        "storyboard.json",
        "sources.txt",
        "qa-report.json",
        "audio-license.json",
        "captions.json",
    ]
    files = [
        {
            "name": name,
            "sha256": hashlib.sha256((directory / name).read_bytes()).hexdigest(),
            "bytes": (directory / name).stat().st_size,
        }
        for name in names
    ]
    data = {
        "version": 1,
        "title": spec.title,
        "topic": spec.topic,
        "qa_passed": report["passed"],
        "playback_speed": report.get("playback_speed", 1.0),
        "files": files,
        "spec_sha256": hashlib.sha256(spec.model_dump_json().encode()).hexdigest(),
    }
    if report.get("pacing_profile"):
        data["pacing_profile"] = report["pacing_profile"]
    dump_json(directory / "manifest.json", data)
    return data


def package_valid(directory, spec, *, expected_speed=None, expected_profile=None):
    try:
        data = read_json(directory / "manifest.json")
        return (
            data["qa_passed"]
            and (expected_speed is None or data.get("playback_speed", 1.0) == expected_speed)
            and (expected_profile is None or data.get("pacing_profile", "legacy-v1") == expected_profile)
            and data.get("spec_sha256") == hashlib.sha256(spec.model_dump_json().encode()).hexdigest()
            and all(
                Path(f["name"]).name == f["name"]
                and hashlib.sha256((directory / f["name"]).read_bytes()).hexdigest() == f["sha256"]
                for f in data["files"]
            )
        )
    except (OSError, KeyError, ValueError):
        return False
