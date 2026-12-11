import React, { useLayoutEffect } from "react";
import {
  AbsoluteFill,
  Sequence,
  useCurrentFrame,
  useVideoConfig,
  spring,
  staticFile,
} from "remotion";
import { Audio } from "@remotion/media";
import { createTikTokStyleCaptions } from "@remotion/captions";
import { scaleLinear } from "@visx/scale";
import type { SceneData, RenderSpec } from "./schema";
import { Scorecards, Receipts, Hypothesis } from "./StoryVisuals";

const colors = {
  cyan: "#55e6ef",
  amber: "#ffd16b",
  coral: "#ff7779",
  green: "#94eeab",
  violet: "#bca3ff",
};
const ink = "#f3f3eb",
  muted = "#969eac";
const panel: React.CSSProperties = {
  background: "#171e2b",
  border: "2px solid #293449",
  borderRadius: 34,
};
type VisualProps = { scene: SceneData; progress: number };

function Bars({ scene, progress }: VisualProps) {
  const values = scene.values,
    max = Math.max(1, ...values),
    width = Math.min(135, 660 / values.length);
  const scale = scaleLinear({ domain: [0, max * 1.12], range: [0, 365] });
  return (
    <div style={{ ...panel, padding: "44px 30px 30px", width: 760 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-around",
          alignItems: "flex-end",
          height: 450,
          borderBottom: "2px solid #414d62",
        }}
      >
        {values.map((v, i) => (
          <div key={i} style={{ width, textAlign: "center" }}>
            <div
              data-fit
              style={{ fontSize: 38, marginBottom: 16, fontWeight: 800 }}
            >
              {Number.isInteger(v) ? v : v.toFixed(1)}
            </div>
            <div
              style={{
                height: Math.max(
                  4,
                  scale(v) *
                    Math.min(1, Math.max(0, progress * 1.6 - i * 0.07)),
                ),
                borderRadius: "16px 16px 0 0",
                background:
                  i === values.length - 1 ? colors[scene.accent] : "#426479",
              }}
            />
          </div>
        ))}
      </div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-around",
          marginTop: 22,
        }}
      >
        {values.map((_, i) => (
          <div
            key={i}
            data-fit
            style={{
              fontSize: values.length > 4 ? 28 : 32,
              textAlign: "center",
              width: Math.max(width, 660 / values.length),
              color: muted,
            }}
          >
            {scene.labels[i] ?? `${i + 1}`}
          </div>
        ))}
      </div>
      <div style={{ fontSize: 22, color: muted, marginTop: 24 }}>
        ILLUSTRATIVE VALUES · SHARED SCALE
      </div>
    </div>
  );
}
function Scatter({ scene, progress }: VisualProps) {
  const pairs = Array.from(
    { length: Math.floor(scene.values.length / 2) },
    (_, i) => [scene.values[2 * i], scene.values[2 * i + 1]],
  );
  const sx = scaleLinear({
    domain: [0, Math.max(1, ...pairs.map((p) => p[0])) + 1],
    range: [65, 680],
  });
  const sy = scaleLinear({
    domain: [0, Math.max(1, ...pairs.map((p) => p[1])) + 1],
    range: [410, 45],
  });
  return (
    <div style={{ ...panel, padding: 20, width: 780 }}>
      <svg width={740} height={490}>
        {[1, 2, 3, 4].map((i) => (
          <line
            key={i}
            x1={65}
            x2={690}
            y1={i * 90}
            y2={i * 90}
            stroke="#293449"
          />
        ))}
        <path
          d="M65 35 V410 H695"
          stroke="#68758c"
          strokeWidth={3}
          fill="none"
        />
        {pairs.map((p, i) => (
          <g
            key={i}
            opacity={Math.min(1, Math.max(0, progress * 3 - i * 0.18))}
          >
            <circle
              cx={sx(p[0])}
              cy={sy(p[1])}
              r={23}
              fill={colors[scene.accent]}
              opacity={0.12}
            />
            <circle
              cx={sx(p[0])}
              cy={sy(p[1])}
              r={12}
              fill={colors[scene.accent]}
            />
          </g>
        ))}
        <text x={380} y={475} fill={muted} textAnchor="middle" fontSize={30}>
          {scene.labels[0]}
        </text>
        <text x={70} y={25} fill={muted} fontSize={28}>
          {scene.labels[1]}
        </text>
      </svg>
    </div>
  );
}
function Table({ scene, progress }: VisualProps) {
  const data = scene.labels.map((row) =>
    row.split("|").map((cell) => cell.trim()),
  );
  return (
    <div style={{ ...panel, width: 760, padding: 35 }}>
      <div style={{ color: muted, fontSize: 24, marginBottom: 24 }}>
        EXAMPLE DATA{" "}
        <span style={{ float: "right", color: colors[scene.accent] }}>
          ● SYNTHETIC
        </span>
      </div>
      {data.map((row, i) => (
        <div
          key={i}
          style={{
            display: "flex",
            gap: 14,
            marginBottom: 14,
            opacity: Math.min(1, Math.max(0, progress * 4 - i * 0.2)),
          }}
        >
          {row.map((cell, j) => (
            <div
              key={j}
              style={{
                flex: 1,
                background:
                  cell === "?" || cell === "999" ? "#493c24" : "#222e40",
                borderRadius: 16,
                padding: "18px 12px",
                textAlign: "center",
                fontSize: row.length > 2 ? 30 : 36,
                fontWeight: 700,
                overflowWrap: "anywhere",
                color: cell === "?" || cell === "999" ? colors.amber : ink,
              }}
              data-fit
            >
              {cell}
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
function ArrayVisual({ scene, progress }: VisualProps) {
  const active = Math.min(
    scene.values.length - 1,
    Math.floor(progress * scene.values.length * 1.2),
  );
  return (
    <div style={{ width: 800 }}>
      <div
        style={{
          display: "flex",
          gap: 12,
          justifyContent: "center",
          flexWrap: "wrap",
        }}
      >
        {scene.values.map((v, i) => (
          <div
            key={i}
            style={{
              textAlign: "center",
              translate: `0px ${i === active ? -22 : 0}px`,
            }}
          >
            <div
              style={{
                ...panel,
                padding: "25px 13px",
                minWidth: 95,
                borderColor: i === active ? colors[scene.accent] : "#293449",
                color: i === active ? colors[scene.accent] : ink,
                fontSize: 46,
                fontWeight: 800,
              }}
            >
              {scene.labels[i]?.toLowerCase() === "unknown" ? "?" : v}
            </div>
            <div style={{ color: muted, fontSize: 27, marginTop: 25 }}>
              {scene.labels[i] ?? i}
            </div>
          </div>
        ))}
      </div>
      <div
        style={{
          textAlign: "center",
          color: colors[scene.accent],
          marginTop: 60,
          fontSize: 30,
        }}
      >
        ONE OBSERVATION AT A TIME
      </div>
    </div>
  );
}
function Flow({ scene, progress }: VisualProps) {
  const fork = scene.flow_kind === "fork";
  if (fork)
    return (
      <div style={{ width: 780, textAlign: "center" }}>
        <div
          style={{
            ...panel,
            padding: 30,
            fontSize: 46,
            fontWeight: 800,
            color: colors[scene.accent],
          }}
        >
          {scene.labels[0]}
        </div>
        <svg width={700} height={140}>
          <path
            d="M350 0 V45 M350 45 L175 120 M350 45 L525 120"
            fill="none"
            stroke={colors[scene.accent]}
            strokeWidth={6}
            strokeDasharray={900}
            strokeDashoffset={900 * (1 - progress)}
          />
        </svg>
        <div style={{ display: "flex", gap: 24 }}>
          {scene.labels.slice(1, 3).map((label) => (
            <div
              key={label}
              data-fit
              style={{
                ...panel,
                flex: 1,
                padding: 30,
                fontSize: 40,
                fontWeight: 800,
              }}
            >
              {label}
            </div>
          ))}
        </div>
      </div>
    );
  return (
    <div
      style={{
        width: 760,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 22,
      }}
    >
      {scene.labels.map((label, i) => (
        <React.Fragment key={i}>
          {i > 0 && (
            <div
              style={{
                fontSize: 42,
                color: colors[scene.accent],
                opacity: progress > i * 0.15 ? 1 : 0.2,
              }}
            >
              ↓
            </div>
          )}
          <div
            data-fit
            style={{
              ...panel,
              padding: "22px 35px",
              width: 650,
              textAlign: "center",
              fontSize: 42,
              fontWeight: 750,
              borderColor:
                progress > i * 0.18 ? colors[scene.accent] : "#293449",
              opacity: progress > i * 0.12 ? 1 : 0.35,
            }}
          >
            {label}
          </div>
        </React.Fragment>
      ))}
    </div>
  );
}
function Comparison({ scene, progress }: VisualProps) {
  return (
    <div style={{ display: "flex", gap: 24, width: 800 }}>
      {scene.labels.slice(0, 2).map((label, i) => (
        <div
          key={label}
          style={{
            ...panel,
            width: 388,
            minHeight: 370,
            padding: 30,
            textAlign: "center",
            opacity: Math.min(1, Math.max(0, progress * 3 - i * 0.35)),
          }}
        >
          <div
            style={{
              fontSize: 110,
              color: i ? colors.green : colors[scene.accent],
              marginBottom: 45,
            }}
          >
            {i ? "↗" : "?"}
          </div>
          <div
            data-fit
            style={{ fontSize: 48, fontWeight: 800, overflowWrap: "anywhere" }}
          >
            {label}
          </div>
        </div>
      ))}
    </div>
  );
}
function Analogy({ scene, progress }: VisualProps) {
  return (
    <div style={{ ...panel, padding: 45, width: 760, textAlign: "center" }}>
      <svg width={220} height={190}>
        <rect
          x={20}
          y={20}
          width={180}
          height={145}
          rx={42}
          fill={colors[scene.accent]}
          opacity={0.12}
        />
        <circle cx={80} cy={80} r={9} fill={colors[scene.accent]} />
        <circle cx={140} cy={80} r={9} fill={colors[scene.accent]} />
        <path
          d={`M75 115 Q110 ${130 + progress * 10} 145 115`}
          fill="none"
          stroke={colors[scene.accent]}
          strokeWidth={7}
          strokeLinecap="round"
        />
      </svg>
      {scene.labels.map((label, i) => (
        <div
          key={i}
          data-fit
          style={{
            fontSize: i ? 38 : 56,
            lineHeight: 1.2,
            fontWeight: 800,
            color: i ? muted : colors[scene.accent],
            marginTop: 20,
          }}
        >
          {label}
        </div>
      ))}
    </div>
  );
}
function Code({ scene, progress }: VisualProps) {
  return (
    <div style={{ ...panel, width: 790, padding: 40, fontFamily: "monospace" }}>
      {scene.labels.map((line, i) => (
        <div
          key={i}
          data-fit
          style={{
            fontSize: 32,
            padding: "20px 0",
            color:
              progress > i / scene.labels.length ? colors[scene.accent] : muted,
          }}
        >
          <span style={{ color: muted, marginRight: 22 }}>{i + 1}</span>
          {line}
        </div>
      ))}
    </div>
  );
}
function Scene({
  scene,
  index,
  duration,
  story = false,
  final = false,
  reveals = [],
}: {
  scene: SceneData;
  index: number;
  duration: number;
  story?: boolean;
  final?: boolean;
  reveals?: RenderSpec["scenes"][number]["reveals"];
}) {
  const frame = useCurrentFrame(),
    { fps } = useVideoConfig();
  const progress = Math.min(1, frame / Math.min(duration * 0.7, fps * 4));
  const appear = spring({
    frame,
    fps,
    config: { damping: 22, stiffness: 140 },
  });
  const Visual = {
    bars: Bars,
    table: Table,
    scatter: Scatter,
    array: ArrayVisual,
    flow: Flow,
    comparison: Comparison,
    analogy: Analogy,
    code: Code,
    scorecards: Scorecards,
    receipts: Receipts,
    hypothesis: Hypothesis,
  }[scene.template];
  return (
    <AbsoluteFill
      style={{
        padding: story && final ? "270px 90px 600px" : "270px 90px 450px",
        color: ink,
        overflow: "hidden",
      }}
    >
      {!story && (
        <div
          style={{
            fontSize: 26,
            letterSpacing: 5,
            color: colors[scene.accent],
            fontWeight: 700,
            marginBottom: 28,
          }}
        >
          {
            [
              "THE HOOK",
              "THE IDEA",
              "WATCH THIS",
              "THE TWIST",
              "TAKE IT WITH YOU",
              "ONE MORE THING",
              "THE TAKEAWAY",
            ][Math.min(index, 6)]
          }
        </div>
      )}
      <div
        data-fit
        style={{
          fontSize: story ? 80 : 86,
          fontWeight: 900,
          letterSpacing: -3,
          lineHeight: 1.05,
          maxHeight: 285,
          marginBottom: 40,
          opacity: story && index === 0 ? 1 : appear,
          translate: `0px ${story && index === 0 ? 0 : (1 - appear) * 25}px`,
        }}
      >
        {scene.title}
      </div>
      <div
        style={{
          flex: 1,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          minHeight: 400,
          scale: 0.97 + appear * 0.03,
        }}
      >
        <Visual scene={scene} progress={progress} reveals={reveals} />
      </div>
      {(!story || final) && (
        <div
          data-fit
          style={{
            marginTop: 30,
            padding: "19px 24px",
            color: colors[scene.accent],
            borderLeft: `5px solid ${colors[scene.accent]}`,
            fontSize: 35,
            lineHeight: 1.2,
            maxHeight: 135,
          }}
        >
          {scene.takeaway}
        </div>
      )}
      {story && final && frame >= duration - 120 && (
        <div
          data-fit
          style={{
            position: "absolute",
            top: 1380,
            left: 90,
            right: 150,
            padding: "18px 25px",
            borderRadius: 22,
            border: `2px solid ${colors.green}`,
            background: "#122b24",
            color: colors.green,
            fontSize: 38,
            fontWeight: 800,
            textAlign: "center",
          }}
        >
          Save for interviews.
        </div>
      )}
    </AbsoluteFill>
  );
}
function Captions({ spec }: { spec: RenderSpec }) {
  const frame = useCurrentFrame(),
    { fps } = useVideoConfig(),
    ms = (frame / fps) * 1000;
  const { pages } = createTikTokStyleCaptions({
    captions:
      spec.pacing_profile === "story-v2"
        ? spec.captions.filter((c) => {
            const scene = spec.scenes.find(
              (s) =>
                frame >= s.from_frame &&
                frame < s.from_frame + s.duration_frames,
            );
            return (
              scene &&
              c.startMs >= (scene.from_frame / fps) * 1000 - 20 &&
              c.startMs <
                ((scene.from_frame + scene.duration_frames) / fps) * 1000
            );
          })
        : spec.captions,
    combineTokensWithinMilliseconds:
      spec.pacing_profile === "story-v2" ? 750 : 950,
  });
  const page = pages.find(
    (p) => ms >= p.startMs && ms < p.startMs + p.durationMs,
  );
  if (!page) return null;
  if (
    spec.pacing_profile === "story-v2" &&
    ms > Math.max(...page.tokens.map((t) => t.toMs)) + 150
  )
    return null;
  return (
    <div
      style={{
        position: "absolute",
        left: 90,
        right: 150,
        top: 1510,
        textAlign: "center",
      }}
    >
      <div
        data-fit
        style={{
          display: "inline-block",
          background: "#080d16ee",
          borderRadius: 22,
          padding: "22px 28px",
          fontWeight: 800,
          fontSize: 51,
          lineHeight: 1.23,
          maxHeight: 180,
        }}
      >
        {page.tokens.map((token, i) => (
          <span
            key={i}
            style={{
              color: ms >= token.fromMs && ms < token.toMs ? "#55e6ef" : ink,
            }}
          >
            {token.text}
          </span>
        ))}
      </div>
    </div>
  );
}
function Chrome({ spec }: { spec: RenderSpec }) {
  const frame = useCurrentFrame();
  return (
    <>
      <div
        style={{
          position: "absolute",
          left: 90,
          right: 150,
          top: 155,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <div
            style={{
              background: "#55e6ef",
              color: "#101722",
              borderRadius: 12,
              padding: "8px 12px",
              fontSize: 28,
              fontWeight: 900,
            }}
          >
            bb.
          </div>
          <span style={{ fontSize: 27, fontWeight: 800, letterSpacing: 1 }}>
            BACKBENCH BYTES
          </span>
        </div>
        <div style={{ fontSize: 23, color: muted }}>
          LEARN IN {Math.round(spec.duration_frames / 30 / spec.playback_speed)}
        </div>
      </div>
      <div
        style={{
          position: "absolute",
          left: 90,
          right: 150,
          top: 1765,
          height: 4,
          background: "#283245",
        }}
      >
        <div
          style={{
            height: 4,
            width: `${(frame / spec.duration_frames) * 100}%`,
            background: "#55e6ef",
          }}
        />
      </div>
      <div
        style={{
          position: "absolute",
          top: 1715,
          left: 90,
          fontSize: 21,
          letterSpacing: 2,
          color: muted,
        }}
      >
        {spec.synthetic_data
          ? "EXAMPLE DATA · REAL CONCEPTS"
          : "ONE CONCEPT. ZERO BORING BITS."}
      </div>
    </>
  );
}
function LayoutCheck() {
  const frame = useCurrentFrame();
  useLayoutEffect(() => {
    const bad = Array.from(
      document.querySelectorAll<HTMLElement>("[data-fit]"),
    ).flatMap((e) => {
      const r = e.getBoundingClientRect();
      // Remotion mounts hidden composition metadata at y=-1,000,000; inspect the visible frame only.
      if (r.bottom < 0 || r.width === 0) return [];
      return e.scrollHeight > e.clientHeight + 3 ||
        e.scrollWidth > e.clientWidth + 3 ||
        r.left < 75 ||
        r.right > 1005 ||
        r.top < 240 ||
        r.bottom > 1705
        ? [
            {
              text: e.innerText,
              rect: { x: r.x, y: r.y, width: r.width, height: r.height },
              scroll: [e.scrollWidth, e.scrollHeight],
              client: [e.clientWidth, e.clientHeight],
            },
          ]
        : [];
    });
    if (bad.length)
      console.warn("BB_LAYOUT:" + JSON.stringify({ frame, issues: bad }));
  }, [frame]);
  return null;
}
export const Reel: React.FC<{ spec: RenderSpec; silent?: boolean }> = ({
  spec,
  silent = false,
}) => (
  <AbsoluteFill
    style={{
      background: "#0c121d",
      color: ink,
      fontFamily: "Arial, Helvetica, sans-serif",
    }}
  >
    <AbsoluteFill
      style={{
        backgroundImage:
          "radial-gradient(ellipse at 15% 25%, #18333b55 0%, transparent 58%), radial-gradient(ellipse at 85% 70%, #28204755 0%, transparent 50%)",
      }}
    />
    <div
      style={{
        position: "absolute",
        inset: 0,
        opacity: 0.18,
        backgroundImage: "radial-gradient(#4b5f7a 1px, transparent 1px)",
        backgroundSize: "30px 30px",
      }}
    />
    {spec.scenes.map((s, i) => (
      <Sequence
        key={i}
        name={s.scene.title}
        from={s.from_frame}
        durationInFrames={s.duration_frames}
      >
        <Scene
          scene={s.scene}
          index={i}
          duration={s.duration_frames}
          story={spec.pacing_profile === "story-v2"}
          final={i === spec.scenes.length - 1}
          reveals={s.reveals}
        />
      </Sequence>
    ))}
    <Captions spec={spec} />
    <Chrome spec={spec} />
    <LayoutCheck />
    {!silent && spec.audio && <Audio src={staticFile(spec.audio)} />}
  </AbsoluteFill>
);
export const Thumbnail: React.FC<{ spec: RenderSpec }> = ({ spec }) => (
  <AbsoluteFill
    style={{
      background: "#0c121d",
      padding: "250px 100px",
      color: ink,
      fontFamily: "Arial, sans-serif",
    }}
  >
    <div style={{ color: "#55e6ef", fontSize: 35, fontWeight: 800 }}>
      BACKBENCH BYTES
    </div>
    <div
      style={{
        fontSize: 126,
        letterSpacing: -5,
        lineHeight: 1.04,
        fontWeight: 900,
        marginTop: 110,
      }}
    >
      {spec.thumbnail_headline}
    </div>
    <div style={{ marginTop: 100 }}>
      {spec.pacing_profile === "story-v2" ? (
        <Scorecards
          scene={{
            ...spec.scenes[0].scene,
            labels: spec.scenes[0].scene.labels.slice(0, 2),
          }}
          progress={1}
        />
      ) : (
        <Analogy
          scene={{
            template: "analogy",
            title: "",
            narration: "",
            takeaway: "",
            labels: ["Your friend before the exam."],
            values: [],
            accent: "cyan",
            flow_kind: "linear",
          }}
          progress={1}
        />
      )}
    </div>
    <div style={{ fontSize: 40, marginTop: 95, color: muted }}>
      One concept. About{" "}
      {Math.round(spec.duration_frames / 30 / spec.playback_speed)} seconds.
    </div>
  </AbsoluteFill>
);
