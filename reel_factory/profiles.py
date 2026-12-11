"""Production policy is snapshotted per batch; published artifacts keep their own timing."""

import re

from .config import setting

STORY = "story-v2"
LEGACY = "legacy-v1"
MIN_SECONDS, MAX_SECONDS = 45, 55
MIN_WPM, MAX_WPM, TARGET_WPM = 140, 165, 145


def current_profile():
    value = setting("PACING_PROFILE", STORY)
    if value not in {STORY, LEGACY}:
        raise ValueError("Unknown pacing profile")
    return value


def story_holds(count):
    # A question beat, room to compare the numbers, then time to read the final CTA.
    values = [0.4, 0.5, 0.8, 0.5]
    return [values[min(i, 3)] for i in range(count - 1)] + [1.5]


def anchor_index(text, anchor):
    def tokens(value):
        return [re.sub(r"\W", "", w).lower() for w in value.split()]

    words, phrase = tokens(text), tokens(anchor)
    matches = [i for i in range(len(words) - len(phrase) + 1) if words[i : i + len(phrase)] == phrase]
    if not phrase or len(matches) != 1:
        raise ValueError(f"Visual anchor must occur exactly once in its narration: {anchor}")
    return matches[0]


def validate_cues(spec, cues):
    seen = set()
    for cue in cues:
        if cue.scene_index >= len(spec.scenes):
            raise ValueError("Visual cue references a missing scene")
        scene = spec.scenes[cue.scene_index]
        if scene.template not in {"scorecards", "receipts", "hypothesis"}:
            raise ValueError("Speech-anchored reveals require scorecards, receipts or hypothesis visuals")
        if cue.label_index >= len(scene.labels):
            raise ValueError("Visual cue references a missing label")
        key = (cue.scene_index, cue.label_index)
        if key in seen:
            raise ValueError("Each visual label may have only one reveal cue")
        seen.add(key)
        anchor_index(scene.narration, cue.anchor)


def resolve_label_cues(scenes, cues):
    """Translate an accidentally copied card label only when its value has one exact spoken match."""
    from .media import normalize

    result = []
    for cue in cues:
        if cue.scene_index >= len(scenes) or cue.label_index >= len(scenes[cue.scene_index].labels):
            raise ValueError("Visual cue references a missing scene or label")
        scene = scenes[cue.scene_index]
        try:
            anchor_index(scene.narration, cue.anchor)
        except ValueError:
            label = scene.labels[cue.label_index]
            if cue.anchor != label or "|" not in label:
                raise ValueError(
                    f"Visual anchor must occur exactly once in its narration: {cue.anchor}"
                ) from None
            value = normalize(label.split("|")[-1])
            words = scene.narration.split()
            matches = [
                (j - i, i, " ".join(words[i:j]))
                for i in range(len(words))
                for j in range(i + 1, min(len(words), i + len(value) + 2) + 1)
                if value and normalize(" ".join(words[i:j])) == value
            ]
            if matches:
                shortest = min(m[0] for m in matches)
                matches = [m for m in matches if m[0] == shortest]
            if len(matches) != 1:
                raise ValueError(f"Card value has no unique spoken reveal: {label}") from None
            cue = cue.model_copy(update={"anchor": matches[0][2]})
        result.append(cue)
    return result


def pacing_checks(render, voice, words):
    speech_seconds = voice.get("speech_seconds", 0)
    wpm = words / max(0.001, speech_seconds) * 60
    return {
        "natural_export_speed": render.playback_speed == 1,
        "speaking_rate": MIN_WPM <= wpm <= MAX_WPM,
        "bounded_holds": 0 < voice.get("inserted_pause_seconds", 0) <= 6,
        "speech_and_holds": abs(
            voice.get("duration", 0) - speech_seconds - voice.get("inserted_pause_seconds", 0)
        )
        < 0.05,
        "visual_reveals": all(r.at_frame < s.duration_frames for s in render.scenes for r in s.reveals),
    }, wpm


def apply_reveal_cues(render, spec, cues):
    from .models import Reveal

    validate_cues(spec, cues)
    scenes, offset = [], 0
    for i, timed in enumerate(render.scenes):
        reveals = []
        for cue in (c for c in cues if c.scene_index == i):
            word = offset + anchor_index(spec.scenes[i].narration, cue.anchor)
            frame = round(render.captions[word].startMs / 1000 * 30) - timed.from_frame
            reveals.append(
                Reveal(label_index=cue.label_index, at_frame=max(0, min(frame, timed.duration_frames - 1)))
            )
        scenes.append(timed.model_copy(update={"reveals": reveals}))
        offset += len(spec.scenes[i].narration.split())
    return render.model_copy(update={"scenes": scenes})


def validate_story_language(spec):
    if re.search(r"\b(?:it|this|bisect|method|function|algorithm)\s+instantly\s+\w+", spec.narration, re.I):
        raise ValueError("Describe the action without an unsupported instantly performance promise")
