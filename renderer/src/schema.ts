import { z } from "zod";
export const sceneSchema = z
  .object({
    template: z.enum([
      "table",
      "bars",
      "scatter",
      "array",
      "flow",
      "comparison",
      "code",
      "analogy",
    ]),
    title: z.string().min(1).max(60),
    narration: z.string(),
    takeaway: z.string().max(90),
    labels: z.array(z.string()).min(1).max(8),
    values: z.array(z.number()).max(16),
    accent: z.enum(["cyan", "amber", "coral", "green", "violet"]),
    flow_kind: z.enum(["linear", "fork"]).default("linear"),
  })
  .strict();
export const specSchema = z
  .object({
    version: z.literal(1),
    playback_speed: z.number().min(0.5).max(2).default(1),
    title: z.string(),
    thumbnail_headline: z.string(),
    duration_frames: z.number().int().min(1200).max(1500),
    scenes: z.array(
      z
        .object({
          scene: sceneSchema,
          from_frame: z.number().int().min(0),
          duration_frames: z.number().int().positive(),
        })
        .strict(),
    ),
    captions: z.array(
      z.object({
        text: z.string(),
        startMs: z.number().nonnegative(),
        endMs: z.number().positive(),
        timestampMs: z.number().nullable(),
        confidence: z.number().nullable(),
      }),
    ),
    audio: z.string(),
    synthetic_data: z.boolean(),
  })
  .strict()
  .superRefine((spec, ctx) => {
    let cursor = 0;
    for (const s of spec.scenes) {
      if (s.from_frame !== cursor)
        ctx.addIssue({ code: "custom", message: "Noncontiguous timeline" });
      cursor += s.duration_frames;
    }
    if (cursor !== spec.duration_frames)
      ctx.addIssue({ code: "custom", message: "Invalid timeline duration" });
    for (const c of spec.captions)
      if (
        c.endMs <= c.startMs ||
        c.endMs > (spec.duration_frames / 30) * 1000 + 1
      )
        ctx.addIssue({ code: "custom", message: "Invalid captions" });
  });
export type SceneData = z.infer<typeof sceneSchema>;
export type RenderSpec = z.infer<typeof specSchema>;
