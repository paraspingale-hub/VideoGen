import { readFile, writeFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { bundle } from "@remotion/bundler";
import {
  renderMedia,
  renderStill,
  selectComposition,
  openBrowser,
} from "@remotion/renderer";
import { specSchema } from "./src/schema.ts";
const [specFile, outputDir, mode = "render"] = process.argv.slice(2);
if (!specFile || !outputDir)
  throw new Error("Usage: node render.ts spec.json output-dir [frames|render]");
const spec = specSchema.parse(JSON.parse(await readFile(specFile, "utf8")));
await mkdir(outputDir, { recursive: true });
const serveUrl = await bundle({
  entryPoint: path.resolve("src/index.ts"),
  publicDir: path.resolve("public"),
  enableCaching: true,
  rspack: true,
});
const browser = await openBrowser("chrome");
const inputProps = { spec, silent: mode === "frames" };
const layoutIssues: unknown[] = [];
const onBrowserLog = ({ text }: { text: string }) => {
  if (!text.startsWith("BB_LAYOUT:")) console.log("Browser:", text);
  if (text.startsWith("BB_LAYOUT:") && layoutIssues.length < 100)
    layoutIssues.push(JSON.parse(text.slice(10)));
};
try {
  const composition = await selectComposition({
    serveUrl,
    id: "BackbenchReel",
    inputProps,
    puppeteerInstance: browser,
    onBrowserLog,
  });
  let last = -1;
  if (mode === "render")
    await renderMedia({
      serveUrl,
      composition,
      inputProps,
      codec: "h264",
      outputLocation: path.join(outputDir, "picture.mp4"),
      audioCodec: "aac",
      crf: 19,
      pixelFormat: "yuv420p",
      concurrency: 3,
      puppeteerInstance: browser,
      onBrowserLog,
      onProgress: ({ progress }) => {
        const step = Math.floor(progress * 10);
        if (step !== last) {
          last = step;
          console.log(`Render ${step * 10}%`);
        }
      },
    });
  const thumb = await selectComposition({
    serveUrl,
    id: "BackbenchThumbnail",
    inputProps: { spec },
    puppeteerInstance: browser,
  });
  await renderStill({
    serveUrl,
    composition: thumb,
    inputProps: { spec },
    output: path.join(outputDir, "thumbnail.png"),
    puppeteerInstance: browser,
  });
  for (let i = 0; i < spec.scenes.length; i++)
    await renderStill({
      serveUrl,
      composition,
      inputProps,
      frame: Math.min(spec.duration_frames - 1, spec.scenes[i].from_frame + 90),
      output: path.join(outputDir, `scene-${i + 1}.png`),
      puppeteerInstance: browser,
    });
  await writeFile(
    path.join(outputDir, "render-report.json"),
    JSON.stringify(
      { frames: spec.duration_frames, scenes: spec.scenes.length, mode },
      null,
      2,
    ),
  );
  await writeFile(
    path.join(outputDir, "layout-report.json"),
    JSON.stringify(
      {
        passed: layoutIssues.length === 0,
        frames_checked: mode === "render" ? spec.duration_frames : 0,
        issues: layoutIssues,
      },
      null,
      2,
    ),
  );
} finally {
  await browser.close({ silent: true });
}
