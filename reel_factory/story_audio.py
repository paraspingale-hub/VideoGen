"""Natural, scene-based narration; no global playback acceleration or duration stretching."""

import gc
import hashlib
import json
import math

import numpy as np
import soundfile as sf
from rapidfuzz.distance import Levenshtein

from .config import setting
from .media import align_words, normalize, synthesize, transcript
from .models import RenderSpec, TimedScene
from .profiles import (
    MAX_SECONDS,
    MAX_WPM,
    MIN_SECONDS,
    MIN_WPM,
    STORY,
    TARGET_WPM,
    apply_reveal_cues,
    story_holds,
    validate_cues,
)
from .store import dump_json, read_json


def synthesize_scenes(spec, directory, provider, engine_speed):
    waves = []
    if provider == "kokoro":
        from kokoro import KPipeline

        pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M", device="cpu")
        for scene in spec.scenes:
            chunks = list(
                pipeline(scene.narration, voice=setting("KOKORO_VOICE", "am_fenrir"), speed=engine_speed)
            )
            waves.append(np.concatenate([np.asarray(c.audio) for c in chunks]))
        del pipeline
        gc.collect()
    else:
        for i, scene in enumerate(spec.scenes):
            path = directory / f"scene-{i + 1}-voice.wav"
            synthesize(scene.narration, path, provider)
            wave, rate = sf.read(path, dtype="float32")
            if rate != 24000 or wave.ndim != 1:
                raise ValueError("Story narration requires mono 24 kHz audio")
            waves.append(wave)
    return waves


def narration_fingerprint(spec, selected, cues):
    return hashlib.sha256(
        (
            spec.model_dump_json()
            + STORY
            + selected
            + setting("KOKORO_VOICE", "am_fenrir")
            + setting("KOKORO_SPEED", "0.85")
            + json.dumps([c.model_dump() for c in cues])
            + "audio-v1"
        ).encode()
    ).hexdigest()


def story_voice_and_timing(spec, directory, job_id, provider, cues):
    validate_cues(spec, cues)
    selected = "kokoro" if provider == "auto" else provider
    fingerprint = narration_fingerprint(spec, selected, cues)
    cache = directory / "timing.json"
    if cache.exists() and (directory / "voice.wav").exists():
        data = read_json(cache)
        if data.get("fingerprint") == fingerprint:
            return RenderSpec.model_validate(data["render_spec"]), data["voice"]
    words = len(spec.narration.split())
    holds = story_holds(len(spec.scenes))
    target_speech = min(
        MAX_SECONDS - sum(holds), max(MIN_SECONDS - sum(holds) + 0.15, words / TARGET_WPM * 60)
    )
    engine_speed = float(setting("KOKORO_SPEED", "0.85"))
    attempts = []
    for attempt in range(3):
        print(
            f"  Natural narration pass {attempt + 1}/3, {selected}, engine speed {engine_speed:.3f}…",
            flush=True,
        )
        waves = synthesize_scenes(spec, directory, selected, engine_speed)
        speech_seconds = sum(len(w) for w in waves) / 24000
        wpm, duration = words / speech_seconds * 60, speech_seconds + sum(holds)
        attempts.append({"engine_speed": engine_speed, "speech_seconds": speech_seconds, "speaking_wpm": wpm})
        if MIN_WPM <= wpm <= MAX_WPM and MIN_SECONDS <= duration <= MAX_SECONDS - 0.04:
            break
        if selected != "kokoro":
            raise ValueError(
                f"Narration duration {duration:.1f}s at {wpm:.0f} WPM needs natural pacing repair"
            )
        engine_speed = min(1.1, max(0.55, engine_speed * speech_seconds / target_speech))
    else:
        raise ValueError(f"Narration duration {duration:.1f}s at {wpm:.0f} WPM failed natural pacing bounds")
    combined, starts, cursor = [], [], 0
    for wave, hold in zip(waves, holds):
        starts.append(cursor / 24000)
        silence = np.zeros(round(hold * 24000), dtype=np.float32)
        combined.extend([wave, silence])
        cursor += len(wave) + len(silence)
    voice = directory / "voice.wav"
    sf.write(voice, np.concatenate(combined), 24000)
    length = cursor / 24000
    asr = transcript(voice, directory / "transcript.json")
    expected, spoken = normalize(spec.narration), normalize(asr["text"])
    wer = Levenshtein.distance(expected, spoken) / max(1, len(expected))
    if wer > 0.22:
        raise ValueError(f"Narration transcription mismatch {wer:.1%}; inspect transcript.json")
    # Align each scene within its actual audio segment so captions cannot fill the intentional holds.
    captions, timed = [], []
    total = math.ceil(length * 30)
    for i, scene in enumerate(spec.scenes):
        start, speech_end = starts[i], starts[i] + len(waves[i]) / 24000
        scene_words = [
            {**w, "start": max(0, w["start"] - start), "end": min(speech_end - start, w["end"] - start)}
            for w in asr["words"]
            if start <= (w["start"] + w["end"]) / 2 < speech_end
        ]
        aligned = align_words(scene.narration, scene_words, speech_end - start)
        for caption in aligned:
            caption.startMs += start * 1000
            caption.endMs += start * 1000
        frame = round(start * 30)
        end_frame = round(starts[i + 1] * 30) if i + 1 < len(starts) else total
        timed.append(TimedScene(scene=scene, from_frame=frame, duration_frames=end_frame - frame))
        captions.extend(aligned)
    render = RenderSpec(
        pacing_profile=STORY,
        playback_speed=1,
        title=spec.title,
        thumbnail_headline=spec.thumbnail_headline,
        duration_frames=total,
        scenes=timed,
        captions=captions,
        audio=f"jobs/{job_id}/mix.wav",
        synthetic_data=spec.synthetic_data,
    )
    render = apply_reveal_cues(render, spec, cues)
    metadata = {
        "provider": selected,
        "engine_speed": engine_speed if selected == "kokoro" else None,
        "raw_duration": speech_seconds,
        "speech_seconds": speech_seconds,
        "inserted_pause_seconds": sum(holds),
        "speaking_wpm": wpm,
        "speed": 1,
        "duration": length,
        "asr_model": asr["model"],
        "word_error_rate": wer,
        "alignment": "scene-bounded-canonical-ASR",
        "pacing_attempts": attempts,
    }
    dump_json(cache, {"fingerprint": fingerprint, "render_spec": render.model_dump(), "voice": metadata})
    return render, metadata
