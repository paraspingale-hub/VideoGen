import React from "react";
import { useCurrentFrame, interpolate } from "remotion";
import type { RenderSpec, SceneData } from "./schema";

const palette = {
  cyan: "#55e6ef",
  amber: "#ffd16b",
  coral: "#ff7779",
  green: "#94eeab",
  violet: "#bca3ff",
};
type Props = {
  scene: SceneData;
  progress: number;
  reveals?: RenderSpec["scenes"][number]["reveals"];
};
const box: React.CSSProperties = {
  background: "#171e2b",
  border: "2px solid #344159",
  borderRadius: 28,
};

function revealProgress(
  frame: number,
  index: number,
  reveals: NonNullable<Props["reveals"]>,
) {
  const cue = reveals.find((r) => r.label_index === index);
  return cue
    ? interpolate(frame - cue.at_frame, [0, 9], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      })
    : 1;
}

function Person({ color }: { color: string }) {
  return (
    <svg width="80" height="95" viewBox="0 0 80 95" aria-hidden>
      <circle cx="40" cy="25" r="17" fill={color} opacity=".9" />
      <path
        d="M10 88V71Q10 47 40 47Q70 47 70 71V88Z"
        fill={color}
        opacity=".25"
      />
      <path
        d="M28 22Q40 10 54 24"
        fill="none"
        stroke="#171e2b"
        strokeWidth="6"
      />
      <path
        d="M31 34Q40 41 49 34"
        fill="none"
        stroke="#171e2b"
        strokeWidth="3"
      />
    </svg>
  );
}

export function Scorecards({ scene, reveals = [] }: Props) {
  const frame = useCurrentFrame();
  return (
    <div
      style={{ width: 800, display: "flex", flexDirection: "column", gap: 22 }}
    >
      {scene.labels.map((row, i) => {
        const [label, ...cells] = row.split("|").map((s) => s.trim());
        const value = cells.join(" · ");
        const p = revealProgress(frame, i, reveals);
        const lower = label.toLowerCase();
        const accent =
          lower === "friend a"
            ? palette.cyan
            : lower === "friend b"
              ? palette.violet
              : lower === "your friend"
                ? scene.accent === "coral"
                  ? palette.coral
                  : palette.amber
                : lower.includes("median") || value.includes("median")
                  ? palette.violet
                  : lower.includes("mean") || value.includes("mean")
                    ? palette.cyan
                    : palette[scene.accent];
        const hero = scene.labels.length === 1 && value.length < 15;
        return (
          <div
            key={i}
            style={{
              ...box,
              minHeight: hero ? 300 : scene.labels.length > 3 ? 100 : 150,
              padding: "22px 28px",
              display: "flex",
              alignItems: "center",
              gap: 25,
              borderColor:
                p > 0 && reveals.some((r) => r.label_index === i)
                  ? accent
                  : "#344159",
              opacity: 0.28 + p * 0.72,
              position: "relative",
            }}
          >
            <div
              style={{
                opacity: p,
                transform: hero ? "scale(1.6)" : undefined,
                margin: hero ? "0 24px" : 0,
              }}
            >
              <Person color={accent} />
            </div>
            <div
              style={{
                flex: 1,
                minWidth: 0,
                opacity: p,
                transform: `translateY(${(1 - p) * 12}px)`,
              }}
            >
              <div
                data-fit
                style={{
                  fontSize: 26,
                  color: "#aab4c5",
                  marginBottom: 10,
                  fontWeight: 700,
                }}
              >
                {label.toUpperCase()}
              </div>
              {value && (
                <div
                  data-fit
                  style={{
                    fontWeight: 850,
                    fontSize: hero
                      ? 90
                      : value.length > 26
                        ? 32
                        : value.length > 17
                          ? 39
                          : 61,
                    lineHeight: 1.15,
                    color: accent,
                  }}
                >
                  {value}
                </div>
              )}
            </div>
            {p < 1 && (
              <div
                style={{
                  position: "absolute",
                  inset: 0,
                  display: "grid",
                  placeItems: "center",
                  fontSize: 55,
                  color: accent,
                  opacity: 1 - p,
                }}
              >
                ?
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function Receipts({ scene, reveals = [] }: Props) {
  const frame = useCurrentFrame();
  return (
    <div style={{ width: 800 }}>
      <div
        style={{
          fontSize: 26,
          color: "#aab4c5",
          marginBottom: 28,
          letterSpacing: 3,
        }}
      >
        YOUR LAST FIVE ORDERS
      </div>
      <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
        {scene.values.map((value, i) => {
          const p = revealProgress(frame, i, reveals),
            party = i === 4;
          const color = party ? palette.amber : palette.cyan;
          return (
            <div
              key={i}
              style={{
                width: 150,
                opacity: 0.18 + p * 0.82,
                transform: `translateY(${party ? -p * 22 : 0}px)`,
              }}
            >
              <svg width="150" height="230" viewBox="0 0 150 230">
                <path
                  d="M4 4H146V212L134 223L121 212L109 223L96 212L84 223L71 212L59 223L46 212L34 223L21 212L4 223Z"
                  fill="#1c293a"
                  stroke={color}
                  strokeWidth="2"
                />
                <path
                  d="M50 56H100V90Q100 110 75 110Q50 110 50 90ZM43 115H107"
                  stroke={color}
                  strokeWidth="4"
                  fill="none"
                />
                <path
                  d="M54 132H96M44 143H106"
                  stroke="#687d99"
                  strokeWidth="3"
                />
                <text
                  x="75"
                  y="183"
                  textAnchor="middle"
                  fill={color}
                  fontSize={value > 999 ? 32 : 39}
                  fontFamily="Arial"
                  fontWeight="800"
                  opacity={p}
                >{`₹${value.toLocaleString("en-IN")}`}</text>
              </svg>
              <div
                data-fit
                style={{
                  textAlign: "center",
                  fontSize: 27,
                  color,
                  marginTop: 16,
                  opacity: p,
                }}
              >
                {scene.labels[i]}
              </div>
            </div>
          );
        })}
      </div>
      <div
        style={{
          fontSize: 30,
          color: palette.amber,
          marginTop: 62,
          textAlign: "center",
          opacity: revealProgress(frame, 4, reveals),
        }}
      >
        ONE PARTY ORDER CHANGES THE PICTURE.
      </div>
    </div>
  );
}

export function Hypothesis({ scene, reveals = [] }: Props) {
  const frame = useCurrentFrame(),
    p = revealProgress(frame, 0, reveals);
  return (
    <div style={{ width: 800, textAlign: "center" }}>
      <div
        style={{
          ...box,
          width: 390,
          margin: "0 auto",
          padding: 22,
          opacity: p,
        }}
      >
        <svg width="90" height="80" viewBox="0 0 90 80">
          <circle cx="45" cy="40" r="20" fill={palette.amber} />
          {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
            <path
              key={a}
              d="M45 4V12"
              stroke={palette.amber}
              strokeWidth="4"
              transform={`rotate(${a} 45 40)`}
            />
          ))}
        </svg>
        <div
          data-fit
          style={{ fontSize: 42, fontWeight: 800, color: palette.amber }}
        >
          {scene.labels[0]}
        </div>
      </div>
      <svg width="700" height="105">
        <path
          d="M350 0V25M350 25L175 100M350 25L525 100"
          fill="none"
          stroke={palette.amber}
          strokeWidth="5"
          strokeDasharray="12 12"
          opacity={p}
        />
      </svg>
      <div style={{ display: "flex", gap: 25 }}>
        {scene.labels.slice(1).map((label, i) => (
          <div key={i} style={{ ...box, flex: 1, padding: "30px 20px" }}>
            <svg width="160" height="100" viewBox="0 0 160 100">
              {i === 0 ? (
                <>
                  <path d="M58 43L80 94L102 43Z" fill={palette.amber} />
                  <path
                    d="M48 43Q42 10 66 16Q80 -7 94 16Q118 10 112 43Z"
                    fill={palette.coral}
                  />
                </>
              ) : (
                <>
                  <rect
                    x="12"
                    y="24"
                    width="56"
                    height="44"
                    rx="17"
                    fill={palette.violet}
                  />
                  <rect
                    x="92"
                    y="24"
                    width="56"
                    height="44"
                    rx="17"
                    fill={palette.violet}
                  />
                  <path
                    d="M68 39Q80 27 92 39M1 23H15M145 23H159"
                    fill="none"
                    stroke={palette.violet}
                    strokeWidth="7"
                  />
                </>
              )}
            </svg>
            <div
              data-fit
              style={{
                fontSize: 36,
                fontWeight: 800,
                color: i ? palette.violet : palette.coral,
              }}
            >
              {label}
            </div>
          </div>
        ))}
      </div>
      <div
        data-fit
        style={{
          fontSize: 28,
          color: palette.amber,
          marginTop: 35,
          opacity: p,
        }}
      >
        POSSIBLE EXPLANATION · INVESTIGATE IT
      </div>
    </div>
  );
}
