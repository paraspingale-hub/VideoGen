from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Template = Literal[
    "table",
    "bars",
    "scatter",
    "array",
    "flow",
    "comparison",
    "code",
    "analogy",
    "scorecards",
    "receipts",
    "hypothesis",
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(Strict):
    id: str
    url: str
    title: str
    text: str
    retrieved_at: str
    sha256: str


class Claim(Strict):
    text: str
    source_ids: list[str] = Field(min_length=1)


class Scene(Strict):
    template: Template
    title: str = Field(min_length=1, max_length=60)
    narration: str = Field(min_length=1, max_length=800)
    takeaway: str = Field(max_length=90)
    labels: list[str] = Field(min_length=1, max_length=8)
    values: list[float] = Field(default_factory=list, max_length=16)
    accent: Literal["cyan", "amber", "coral", "green", "violet"] = "cyan"
    flow_kind: Literal["linear", "fork"] = "linear"

    @model_validator(mode="after")
    def visual_contract(self):
        if self.template in ("bars", "array", "receipts") and len(self.labels) != len(self.values):
            raise ValueError("Bars and arrays require one label for every numeric value")
        if self.template == "scatter" and (
            len(self.labels) != 2 or len(self.values) < 4 or len(self.values) % 2
        ):
            raise ValueError("Scatter requires exactly two axis labels and complete x,y pairs")
        if self.template == "comparison" and len(self.labels) != 2:
            raise ValueError("Comparison requires exactly two labels")
        if self.template in ("table", "scorecards") and (
            self.values or len(self.labels) > 6 or any(len(row.split("|")) > 4 for row in self.labels)
        ):
            raise ValueError("Table uses row text only: no values, at most six rows and four cells per row")
        if self.template == "flow" and self.flow_kind == "fork" and len(self.labels) != 3:
            raise ValueError("Fork requires one parent and two child labels")
        if self.template == "hypothesis" and (len(self.labels) != 3 or self.values):
            raise ValueError("A possible shared cause requires three labels and no invented numerical proof")
        return self


class ReelSpec(Strict):
    version: Literal[1] = 1
    title: str = Field(max_length=60)
    topic: str
    objective: str
    hook: str
    hook_type: Literal["problem", "myth", "challenge", "interview"]
    scenes: list[Scene] = Field(min_length=4, max_length=7)
    claims: list[Claim] = Field(min_length=1)
    sources: list[Source] = Field(min_length=1)
    instagram_caption: str
    thumbnail_headline: str = Field(max_length=50)
    hashtags: list[str] = Field(min_length=1, max_length=8)
    synthetic_data: bool = True

    @property
    def narration(self):
        return " ".join(s.narration for s in self.scenes)

    @model_validator(mode="after")
    def valid_evidence(self):
        ids = {s.id for s in self.sources}
        if any(not set(c.source_ids) <= ids for c in self.claims):
            raise ValueError("Claim refers to an unknown source")
        if len(self.narration.split()) < 75 or len(self.narration.split()) > 145:
            raise ValueError("Narration must contain 75–145 words before voice timing")
        if not self.scenes[-1].narration.endswith("Save for interviews."):
            raise ValueError("Final narration must end with Save for interviews.")
        for scene in self.scenes:
            if scene.template in ("bars", "array", "scatter") and not scene.values:
                raise ValueError("Numeric visual requires values")
        return self


class Batch(Strict):
    reels: list[ReelSpec] = Field(min_length=1, max_length=4)
    story_cues: list[list["StoryCue"]] = Field(default_factory=list)


class StoryCue(Strict):
    scene_index: int = Field(ge=0, le=6)
    label_index: int = Field(ge=0, le=7)
    anchor: str = Field(min_length=1, max_length=160)


class Reveal(Strict):
    label_index: int = Field(ge=0, le=7)
    at_frame: int = Field(ge=0)


class Review(Strict):
    passed: bool
    issues: list[str]


class Caption(Strict):
    text: str
    startMs: float = Field(ge=0)
    endMs: float = Field(gt=0)
    timestampMs: float | None = None
    confidence: float | None = None


class TimedScene(Strict):
    scene: Scene
    from_frame: int = Field(ge=0)
    duration_frames: int = Field(gt=0)
    reveals: list[Reveal] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_reveals(self):
        if any(
            r.label_index >= len(self.scene.labels) or r.at_frame >= self.duration_frames
            for r in self.reveals
        ):
            raise ValueError("Visual reveal falls outside its scene or references a missing label")
        return self


class RenderSpec(Strict):
    version: Literal[1] = 1
    playback_speed: float = Field(default=1.0, ge=0.5, le=2.0)
    pacing_profile: Literal["legacy-v1", "story-v2"] = "legacy-v1"
    title: str
    thumbnail_headline: str
    duration_frames: int = Field(ge=1200, le=1650)
    scenes: list[TimedScene]
    captions: list[Caption]
    audio: str
    synthetic_data: bool = True

    @model_validator(mode="after")
    def timeline_valid(self):
        cursor = 0
        for scene in self.scenes:
            if scene.from_frame != cursor:
                raise ValueError("Scenes must be contiguous")
            cursor += scene.duration_frames
        if cursor != self.duration_frames:
            raise ValueError("Timeline does not cover composition")
        if any(c.endMs <= c.startMs or c.endMs > self.duration_frames / 30 * 1000 + 1 for c in self.captions):
            raise ValueError("Invalid caption interval")
        return self
