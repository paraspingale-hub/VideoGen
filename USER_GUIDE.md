# Backbench Bytes: User Guide

Backbench Bytes turns a topic into short, source-supported educational videos (vertical reels). It researches documentation, creates a script and storyboard, generates narration, renders animated scenes with captions, checks the resulting files, and can optionally deliver a validated package to Google Drive and update Google Sheets.

This guide describes the repository as it works today. Some integrations require your own API credentials and Google Cloud configuration. Creating videos can use local compute and download speech or transcription models on first use.

## What the project does

The production pipeline follows these stages:

1. **Topic intake** — A topic comes from the command line, the local dashboard, or an optional Google Sheets queue.
2. **Research** — The app selects registered documentation URLs for supported subjects or reads official HTTPS URLs supplied with the topic. It extracts readable text and records retrieval time and a content hash. Research text is cached locally for up to seven days.
3. **Script and storyboard** — Gemini is used when configured, with Ollama as a writing fallback. The optional `--seed-eda` mode uses authored Exploratory Data Analysis scripts instead of an LLM request. Content is validated against a structured schema: scenes, narration, claims, and cited sources must be present, and numeric visual data must match its labels.
4. **Narration and timing** — Voice selection can use Gemini, local Qwen/MLX when installed, or Kokoro. `auto` chooses an available provider. Speech is transcribed with Faster-Whisper and aligned to the script for caption timing. Some timing is interpolated; this is not dedicated forced alignment.
5. **Rendering and audio** — The Remotion renderer creates a 1080 × 1920, 30 fps video with animated scenes, captions, narration, procedural music and effects, and a thumbnail. The export pace is controlled by `PLAYBACK_SPEED` (the checked-in example sets 1.3×).
6. **Quality checks** — FFmpeg decodes the full video and checks duration, dimensions, codecs, frame rate, captions, scene timing, narration/transcription similarity, layout, loudness, and package files. A failed check marks the job failed and prevents upload.
7. **Optional delivery** — With Google authorization and destinations configured, validated packages can be uploaded to Drive and recorded in Sheets. A local-only run does not require Google authorization. The project does not publish to Instagram.

Passing automated checks is a technical screen, not a guarantee that every factual statement is correct or that a voice sounds appealing. Review the script, sources, and video before public use.

## Requirements

- Python 3.12
- `uv` for Python environment and command management
- Node.js and npm for the Remotion renderer
- FFmpeg and FFprobe on `PATH`
- Enough free disk space for model files, intermediate frames, and video exports (the default production reserve is 10 GB)
- Network access for package installation, online research, Gemini, or Google services as applicable

Kokoro and Faster-Whisper are installed by the `voice` extra. MLX-Audio/Qwen support is optional and intended for compatible Apple Silicon Macs. The Google scheduler commands use macOS LaunchAgents; the basic CLI and renderer are not dependent on the dashboard scheduler.

## Install and check readiness

From the repository root:

```sh
uv sync --extra voice
cd renderer
npm ci
cd ..
uv run --extra voice reel-factory doctor
```

`doctor` checks the Python version, FFmpeg tools, Node, renderer dependencies, voice packages, configured Gemini credentials, Google token, and available disk reserve. Missing optional integrations do not necessarily prevent local-only generation.

Create a private local configuration file when you need API credentials:

```sh
uv run --extra voice reel-factory init-config
```

This creates `.env` from `.env.example` without overwriting an existing file. Put credentials in `.env` on your own machine; never commit it, paste it into issues, or include it in screenshots. Set `GEMINI_ENABLED_SLOTS` only to keys whose quota and billing status you have verified. API key slots belonging to the same cloud project share that project's quota. Ollama must be running locally if you want to use its fallback.

## Generate videos locally

The deterministic authored EDA example avoids an LLM text-generation request, but still needs working narration, transcription, rendering, and their model/runtime requirements:

```sh
uv run --extra voice reel-factory generate --seed-eda --voice kokoro
```

To create a model-written batch for a registered topic:

```sh
uv run --extra voice reel-factory generate --topic Redis --count 4 --voice auto
```

For a subject without registered sources, supply its official documentation URLs through the dashboard or Google Sheet. The basic `generate` CLI currently accepts a topic but does not expose source URL flags; use the dashboard or sheet intake for such topics.

Useful commands:

```sh
uv run --extra voice reel-factory status
uv run --extra voice reel-factory retry <job-id>
uv run --extra voice reel-factory verify
uv run --extra voice reel-factory draft --topic Redis --count 1
uv run --extra voice reel-factory benchmark --providers kokoro
```

`draft` exercises research and writing without rendering videos. `benchmark` creates voice samples and reports measured times; it does not judge voice quality. Run heavy rendering separately from voice benchmarks on memory-constrained machines.

## Use the local dashboard

The dashboard is served locally and is intended for the machine running the project. Start it with:

```sh
uv run --extra voice reel-factory dashboard serve
```

Open `http://127.0.0.1:8766`. Enter a topic, add optional instructions or source URLs, and submit a batch. Use the reels view to play or download local results and copy captions or scripts. Closing the browser does not cancel a job that the service is processing. The dashboard's `install`, `open`, and `remove` commands manage the separate dashboard service; they do not install or remove the production Google worker.

## Optional Google Drive and Sheets workflow

Google delivery is optional. To enable it, create a Google Cloud project and configure the Drive, Sheets, and Picker APIs plus a Web OAuth client for the localhost setup flow. Use the exact localhost origin and callback documented by the setup requirements in your own Google Cloud project. Keep the client secret and Picker key private, and restrict the Picker key to the local origin and Picker API. Then run:

```sh
uv run --extra voice reel-factory google-setup
```

The browser flow authorizes the app and lets you choose a Drive destination and spreadsheet. The application requests the narrow `drive.file` scope and creates or uses its own `Topics`, `Reels`, and `Metrics` tabs; it is designed to preserve unrelated existing tabs.

For Sheet intake, add a **new row** for every batch:

| Column | Value |
| --- | --- |
| A | Leave blank; the worker assigns an input ID. |
| B | Required topic. |
| C | Optional style, audience, or learning instructions. |
| D | Optional official source URLs, separated by commas or newlines. |
| E–G | Leave blank for the worker's status, progress, and error information. |

The worker polls every five minutes by default, processes one broad topic at a time, and defaults to at most four delivered reels per Indian calendar day. Keep the Mac awake, online, and logged in for scheduled processing. A failed or partially failed row can be set to `Retry` after correcting its cause; completed reels from a partial batch are reused. Use a new row for new work because input IDs provide duplicate protection. The worker does not bypass the daily limit when manually awakened.

Run one intake cycle manually with:

```sh
uv run --extra voice reel-factory worker --once
```

Install or remove the macOS scheduled worker with:

```sh
uv run --extra voice reel-factory schedule --install
uv run --extra voice reel-factory schedule --remove
```

Installation requires completed Google setup. On macOS, the scheduler deploys a private runtime under Application Support so the background worker can run reliably. It executes while the user is logged in and the Mac is awake; it is not a hosted service. Removing it preserves application data.

## Where files are stored

By default, generated packages are written under `output/<date>/<job-id>/`. Runtime state, SQLite job records, source cache, tokens, logs, and benchmarks are under `state/`. Set `REEL_FACTORY_OUTPUT_DIR` or `REEL_FACTORY_STATE_DIR` to choose different locations. The macOS scheduled deployment uses its private Application Support runtime for these files.

A finished local package can include:

- `final.mp4` — validated video export.
- `thumbnail.png` — video thumbnail.
- `script.txt` and `caption.txt` — narration and social caption/hashtags.
- `storyboard.json` — structured scenes, claims, sources, and visual instructions.
- `sources.txt` — source references, retrieval times, and hashes.
- `captions.json` — timed caption data.
- `qa-report.json` — individual export checks and measured audio/video properties.
- `manifest.json` — package file hashes and validation metadata.
- `audio-license.json` — information about the original procedural music/effects.
- Intermediate audio, scene images, timing data, and render logs for diagnosis.

`LocalReady` means the local export passed validation. `Ready` means the Google delivery completed. A Google authorization or upload problem can leave a valid local package available for recovery.

## Troubleshooting

- **`doctor` reports a missing tool:** Install the named dependency and rerun `doctor`. Confirm FFmpeg and FFprobe can be found from the same shell used to run the CLI.
- **A topic needs sources:** Supply official public HTTPS documentation URLs. Private-network URLs, unreadable pages, and sources with too little extracted text are rejected. The research reader allows up to six URLs per topic.
- **Gemini calls fail or hit quota:** Check the key, project association, model access, and quota in your own provider account. Reduce enabled key slots to verified projects. The app uses bounded request timeouts; retry after fixing access or quota.
- **Voice package is unavailable:** Use `uv sync --extra voice`. For `auto`, check which provider is installed/configured. MLX/Qwen needs the optional `mlx` extra and compatible hardware.
- **Speech verification or timing fails:** Inspect the job error and generated transcript. ASR comparison can reject substantial mismatch, and caption alignment is approximate where words do not match.
- **Rendering fails:** Check `render.log`, renderer dependencies (`cd renderer && npm ci`), FFmpeg availability, and free disk space. Scene PNGs and render specs are retained in the package directory for inspection.
- **Google authorization or upload fails:** Run `google-setup` again and check the selected destination permissions. Local validated outputs remain available; retry the failed job after restoring authorization.
- **A scheduled job does not run:** Confirm the Mac is awake, the owner account is logged in, Google setup is complete, and the scheduler is installed. Review worker logs in the private runtime's `state/` directory.

## Development checks

```sh
uv run --extra voice pytest -q
uv run --extra voice reel-factory verify
cd renderer
npx tsc --noEmit
npm run dev
```

Tests cover pipeline and web behavior. `verify` rechecks existing output packages; it is not a substitute for reviewing the educational content. `npm run dev` opens the Remotion preview environment.

## Privacy, licensing, and public release

- Do not commit `.env`, OAuth tokens, private state, logs containing sensitive data, generated credentials, or production output. Review `git status` and `.gitignore` before pushing.
- Research may send supplied topic/source text to the configured model provider. Review that provider's privacy and retention terms before using sensitive material.
- Videos and scripts are generated from third-party documentation. Follow each source's terms and attribute sources as appropriate for your use.
- Music and scene-change effects are procedural and their package includes a CC0 declaration.
- Remotion is source-available and its licensing terms may require a paid license for some uses. Review Remotion's current license and eligibility terms before commercial or organizational use.
- Automated checks do not establish factual accuracy, legal clearance, or subjective production quality.

## Project map

| Path | Purpose |
| --- | --- |
| `reel_factory/cli.py` | Command-line interface and operations. |
| `reel_factory/pipeline.py` | Queueing, resumable production stages, retries, QA, and worker flow. |
| `reel_factory/content.py`, `research.py`, `eda.py` | Content generation/repair, documentation research, and authored EDA fixture. |
| `reel_factory/media.py`, `quality.py` | Voice, captions/timing, audio processing, rendering orchestration, and export validation. |
| `reel_factory/google.py`, `setup_google.py` | Optional Google authorization, Sheet intake/status, and Drive delivery. |
| `reel_factory/store.py`, `config.py`, `deployment.py` | SQLite state, configuration paths, and private runtime deployment. |
| `reel_factory/web/` | Local dashboard server, APIs, launcher, and static assets. |
| `renderer/` | Remotion composition and TypeScript rendering project. |
| `skills/` | Project-specific content and production guidance used by the workflow. |
| `tests/` | Python tests for the factory, web interface, and delivery. |

For a compact overview see [README.md](README.md). `START_HERE.md` is the dashboard quick start, `TESTING.md` records verification results, and `IMPLEMENTATION.md` documents phase gates and known limitations.
