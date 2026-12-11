import base64
import gc
import hashlib
import json
import math
import re
import subprocess
import wave
from pathlib import Path

import numpy as np
import soundfile as sf
from num2words import num2words
from rapidfuzz.distance import Levenshtein

from .config import credentials, setting
from .models import Caption, RenderSpec, TimedScene
from .providers import gemini
from .store import dump_json, read_json


def run(args, *, cwd=None, log=None):
    result = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True)
    if log:
        Path(log).write_text(result.stdout + "\n" + result.stderr)
    if result.returncode:
        raise RuntimeError(f"{Path(str(args[0])).name} failed: " + result.stderr[-1500:])
    return result


def probe(path):
    return json.loads(
        run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path]).stdout
    )


def synthesize(text, path, provider, *, engine_speed=None):
    if provider == "gemini":
        result = gemini(
            {
                "contents": [
                    {
                        "parts": [
                            {
                                "text": "Read the following EXACTLY, in English. Sound like an energetic, playful male friend "
                                "explaining a concept, clearly and naturally. No introduction. Do not speak these instructions.\n"
                                + text
                            }
                        ]
                    }
                ],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {
                        "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": setting("GEMINI_VOICE", "Puck")}}
                    },
                },
            },
            setting("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"),
        )
        part = next(p["inlineData"] for p in result["candidates"][0]["content"]["parts"] if "inlineData" in p)
        rate = int(re.search(r"rate=(\d+)", part.get("mimeType", "rate=24000")).group(1))
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes(base64.b64decode(part["data"]))
    elif provider == "qwen":
        from mlx_audio.tts.utils import load_model

        model = load_model(setting("QWEN_TTS_MODEL", "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-4bit"))
        chunks = list(
            model.generate(
                text=text,
                voice="Ryan",
                lang_code="English",
                instruct="Energetic, friendly, playful and clearly spoken. Explain like a helpful friend.",
            )
        )
        sf.write(path, np.concatenate([np.asarray(c.audio) for c in chunks]), chunks[0].sample_rate)
        del model, chunks
        gc.collect()
    elif provider == "kokoro":
        from kokoro import KPipeline

        pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M", device="cpu")
        chunks = list(
            pipeline(
                text,
                voice=setting("KOKORO_VOICE", "am_fenrir"),
                speed=engine_speed or float(setting("KOKORO_SPEED", "0.85")),
            )
        )
        sf.write(path, np.concatenate([np.asarray(c.audio) for c in chunks]), 24000)
        del pipeline, chunks
        gc.collect()
    else:
        raise ValueError("Voice provider must be auto, gemini, qwen, or kokoro")


def transcript(path, cache_path):
    if cache_path.exists():
        data = read_json(cache_path)
        if data.get("audio_sha256") == hashlib.sha256(path.read_bytes()).hexdigest():
            return data
    from faster_whisper import WhisperModel

    model = WhisperModel(setting("ASR_MODEL", "small.en"), device="cpu", compute_type="int8", cpu_threads=4)
    decoded = cache_path.with_name("asr-input.wav")
    run(["ffmpeg", "-y", "-v", "error", "-i", path, "-ar", "16000", "-ac", "1", decoded])
    waveform, _ = sf.read(decoded, dtype="float32")
    segments, _ = model.transcribe(
        waveform,
        language="en",
        word_timestamps=True,
        beam_size=5,
        vad_filter=False,
        condition_on_previous_text=False,
    )
    words = [
        {"text": w.word.strip(), "start": w.start, "end": w.end, "probability": w.probability}
        for segment in segments
        for w in (segment.words or [])
    ]
    data = {
        "words": words,
        "text": " ".join(w["text"] for w in words),
        "audio_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "model": setting("ASR_MODEL", "small.en"),
    }
    dump_json(cache_path, data)
    del model
    gc.collect()
    return data


def normalize(text):
    text = text.lower().replace("e d a", "eda").replace("e.d.a.", "eda")
    text = re.sub(r"\d+(?:\.\d+)?", lambda m: num2words(m.group()), text)
    # Ignore punctuation, not differing words or numbers.
    return [word for word in re.findall(r"[a-z0-9]+", text) if word != "and"]


def align_words(text, words, end):
    """Map canonical words to ASR timestamps using edit alignment; retain written terminology."""
    canonical = text.split()
    left = [re.sub(r"\W", "", w.lower()) for w in canonical]
    right = [re.sub(r"\W", "", w["text"].lower()) for w in words]
    anchors = {}
    for block in Levenshtein.opcodes(left, right):
        if block.tag == "equal":
            for a, b in zip(range(block.src_start, block.src_end), range(block.dest_start, block.dest_end)):
                anchors[a] = (words[b]["start"], words[b]["end"])
    captions = []
    for i, text_word in enumerate(canonical):
        if i in anchors:
            start, stop = anchors[i]
        else:
            prev = max((a for a in anchors if a < i), default=-1)
            nxt = min((a for a in anchors if a > i), default=len(canonical))
            lo = anchors[prev][1] if prev >= 0 else 0
            hi = anchors[nxt][0] if nxt < len(canonical) else end
            step = max(0.02, (hi - lo) / (nxt - prev - 1))
            start, stop = lo + (i - prev - 1) * step, lo + (i - prev) * step
        start = max(0, min(start, end - 0.01))
        stop = min(end, max(start + 0.01, stop))
        captions.append(
            Caption(
                text=(" " if i else "") + text_word,
                startMs=round(start * 1000, 2),
                endMs=round(stop * 1000, 2),
            )
        )
    return captions


def voice_and_timing(spec, directory, job_id, provider="auto", *, profile="legacy-v1", cues=None):
    if profile == "story-v2":
        from .story_audio import story_voice_and_timing

        return story_voice_and_timing(spec, directory, job_id, provider, cues or [])
    fingerprint = hashlib.sha256(
        (
            spec.model_dump_json()
            + provider
            + setting("KOKORO_VOICE", "am_fenrir")
            + setting("KOKORO_SPEED", "0.85")
            + setting("GEMINI_VOICE", "Puck")
        ).encode()
    ).hexdigest()
    cached = directory / "timing.json"
    if cached.exists() and (directory / "voice.wav").exists():
        data = read_json(cached)
        if data["fingerprint"] == fingerprint:
            render = RenderSpec.model_validate(data["render_spec"])
            return render.model_copy(
                update={"playback_speed": float(setting("PLAYBACK_SPEED", "1.0"))}
            ), data["voice"]
    providers = (
        ["gemini", "qwen", "kokoro"]
        if provider == "auto" and credentials()
        else ["qwen", "kokoro"]
        if provider == "auto"
        else [provider]
    )
    failures = []
    raw = directory / "voice-raw.wav"
    selected = None
    for name in providers:
        try:
            print(f"  Synthesizing narration with {name}…", flush=True)
            synthesize(spec.narration, raw, name)
            selected = name
            break
        except Exception as exc:
            failures.append(f"{name}: {type(exc).__name__}")
    if selected is None:
        raise RuntimeError("All voice providers failed: " + "; ".join(failures))
    duration = float(probe(raw)["format"]["duration"])
    speed = duration / 44.5
    if not 0.80 <= speed <= 1.22:
        raise ValueError(f"Narration duration {duration:.1f}s needs script repair (outside pacing limit)")
    voice = directory / "voice.wav"
    run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-af", f"atempo={speed}", "-ar", "24000", voice])
    length = float(probe(voice)["format"]["duration"])
    asr = transcript(voice, directory / "transcript.json")
    expected, spoken = normalize(spec.narration), normalize(asr["text"])
    wer = Levenshtein.distance(expected, spoken) / max(1, len(expected))
    if wer > 0.22:
        raise ValueError(f"Narration transcription mismatch {wer:.1%}; inspect transcript.json")
    captions = align_words(spec.narration, asr["words"], length)
    scenes, index, cursor = [], 0, 0
    total = math.ceil((length + 0.5) * 30)
    for i, scene in enumerate(spec.scenes):
        index += len(scene.narration.split())
        boundary = round(captions[index].startMs / 1000 * 30) if i < len(spec.scenes) - 1 else total
        boundary = max(cursor + 1, boundary)
        scenes.append(TimedScene(scene=scene, from_frame=cursor, duration_frames=boundary - cursor))
        cursor = boundary
    render = RenderSpec(
        playback_speed=float(setting("PLAYBACK_SPEED", "1.0")),
        title=spec.title,
        thumbnail_headline=spec.thumbnail_headline,
        duration_frames=total,
        scenes=scenes,
        captions=captions,
        audio=f"jobs/{job_id}/mix.wav",
        synthetic_data=spec.synthetic_data,
    )
    metadata = {
        "provider": selected,
        "engine_speed": float(setting("KOKORO_SPEED", "0.85")) if selected == "kokoro" else None,
        "failures": failures,
        "raw_duration": duration,
        "speed": speed,
        "duration": length,
        "asr_model": asr["model"],
        "word_error_rate": wer,
        "alignment": "canonical-text-to-ASR-edit-alignment",
    }
    dump_json(cached, {"fingerprint": fingerprint, "render_spec": render.model_dump(), "voice": metadata})
    return render, metadata


def original_music(directory, duration):
    """Create an original quiet rhythmic bed; no external media/license dependency."""
    sr = 24000
    t = np.arange(int(sr * duration)) / sr
    beat = 60 / 100
    music = np.zeros_like(t)
    for n in range(math.ceil(duration / beat)):
        offset = t - n * beat
        hit = (offset >= 0) & (offset < 0.20)
        music[hit] += (
            0.075
            * np.sin(2 * np.pi * (55 * offset[hit] + 15 * np.exp(-offset[hit] * 30)))
            * np.exp(-offset[hit] * 23)
        )
        note = [130.81, 155.56, 196.00, 174.61][(n // 4) % 4]
        pluck = (offset >= 0) & (offset < beat * 0.9)
        music[pluck] += 0.025 * np.sin(2 * np.pi * note * offset[pluck]) * np.exp(-offset[pluck] * 9)
    for semitone in [0, 3, 7]:
        music += 0.008 * np.sin(2 * np.pi * 130.81 * 2 ** (semitone / 12) * t)
    music *= np.minimum(1, t / 0.5) * np.minimum(1, (duration - t) / 0.7)
    sf.write(directory / "music.wav", music, sr)
    dump_json(
        directory / "audio-license.json",
        {
            "origin": "Original procedural composition",
            "generator": "reel_factory.media.original_music",
            "third_party_samples": False,
            "license": "CC0-1.0",
            "bpm": 100,
        },
    )


def mix_audio(directory, render):
    duration = render.duration_frames / 30
    original_music(directory, duration)
    # Quiet original scene-change chimes, separate from speech.
    sr = 24000
    effects = np.zeros(int(sr * duration))
    for scene in render.scenes[1:]:
        start = int(scene.from_frame / 30 * sr)
        n = min(int(sr * 0.12), len(effects) - start)
        t = np.arange(n) / sr
        effects[start : start + n] += 0.035 * np.sin(2 * np.pi * 880 * t) * np.exp(-t * 45)
    sf.write(directory / "effects.wav", effects, sr)
    run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            directory / "voice.wav",
            "-i",
            directory / "music.wav",
            "-i",
            directory / "effects.wav",
            "-filter_complex",
            "[0:a]apad,asplit=2[v][side];[1:a][side]sidechaincompress=threshold=0.025:ratio=8:attack=10:release=250[m];"
            "[v][m][2:a]amix=inputs=3:duration=longest:normalize=0,loudnorm=I=-16:TP=-1:LRA=9[out]",
            "-map",
            "[out]",
            "-t",
            str(duration),
            "-ar",
            "48000",
            directory / "mix.wav",
        ]
    )


def finalize(directory):
    """Apply synchronized playback pacing and two-pass normalization without changing speech pitch."""
    render = RenderSpec.model_validate(read_json(directory / "render-spec.json"))
    speed = render.playback_speed
    tempo = f"atempo={speed}," if speed != 1 else ""
    picture = directory / "picture.mp4"
    measured = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            picture,
            "-af",
            tempo + "loudnorm=I=-16:TP=-1.5:LRA=9:print_format=json",
            "-f",
            "null",
            "-",
        ]
    )
    data = json.loads(re.search(r'\{\s*"input_i".*?\}', measured.stderr, re.S).group())
    audio_filter = tempo + (
        f"loudnorm=I=-16:TP=-1.5:LRA=9:measured_I={data['input_i']}:"
        f"measured_TP={data['input_tp']}:measured_LRA={data['input_lra']}:"
        f"measured_thresh={data['input_thresh']}:offset={data['target_offset']}:linear=true"
    )
    video_args = (
        ["-c:v", "copy"]
        if speed == 1
        else [
            "-vf",
            f"setpts=(PTS-STARTPTS)/{speed},fps=30",
            "-c:v",
            "libx264",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
        ]
    )
    run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            picture,
            *video_args,
            "-af",
            audio_filter,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            directory / "final.mp4",
        ]
    )
    dump_json(directory / "captions.json", export_captions(render))


def export_captions(render):
    result = []
    for caption in render.captions:
        data = caption.model_dump()
        for key in ("startMs", "endMs", "timestampMs"):
            if data.get(key) is not None:
                data[key] = round(data[key] / render.playback_speed, 2)
        result.append(data)
    return result
