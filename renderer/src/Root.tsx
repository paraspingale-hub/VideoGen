import { Composition, Still } from "remotion";
import { Reel, Thumbnail } from "./Composition";
import type { RenderSpec } from "./schema";
const example: RenderSpec = {
  version: 1,
  playback_speed: 1,
  pacing_profile: "legacy-v1",
  title: "Meet your data",
  thumbnail_headline: "DATA BEFORE MODELS",
  duration_frames: 1350,
  audio: "",
  synthetic_data: true,
  scenes: [
    {
      from_frame: 0,
      duration_frames: 1350,
      reveals: [],
      scene: {
        template: "bars",
        title: "YOUR DATA HAS A STORY.",
        narration: "",
        takeaway: "Ask good questions before trusting a model.",
        labels: ["Valid", "Missing", "Unusual"],
        values: [8, 3, 1],
        accent: "cyan",
        flow_kind: "linear",
      },
    },
  ],
  captions: [],
};
export const RemotionRoot = () => (
  <>
    <Composition
      id="BackbenchReel"
      component={Reel}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={1350}
      defaultProps={{ spec: example, silent: false }}
      calculateMetadata={({ props }) => ({
        durationInFrames: props.spec.duration_frames,
      })}
    />
    <Still
      id="BackbenchThumbnail"
      component={Thumbnail}
      width={1080}
      height={1920}
      defaultProps={{ spec: example }}
    />
  </>
);
