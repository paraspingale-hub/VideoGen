# Backbench Bytes

Topic → research → script → male narration → animated 1080×1920 reel → QA → Drive + Sheet.

For everyday use, double-click **Backbench Bytes** on the Desktop or open **http://127.0.0.1:8766**. Enter a topic, click Create 4 reels, and use My reels for playback, downloads and captions. [START_HERE.md](START_HERE.md) covers the dashboard and the optional Sheet workflow.

The dashboard is a local FastAPI service with HTML/CSS/JavaScript assets. It submits stable IDs to the existing Sheet queue, reads real job stages from SQLite and uses the same serialized worker and daily allowance. Closing the browser leaves production running. The separate dashboard LaunchAgent and Desktop launcher run from the private Application Support runtime. `reel-factory dashboard install`, `open`, `serve` and `remove` manage this interface; removing it preserves the production worker and all data.

New batches use **natural 1× playback and 45–55 second stories**. Each reel follows one relatable example from a question through a consequence to a useful takeaway. Male narration targets about 145 spoken words per minute; the 140–165 WPM check excludes inserted question/reveal/CTA pauses. Speech is synthesized by scene, with caption and visual reveals anchored to the spoken words. New scripts aim for 100–120 words. `PACING_PROFILE=story-v2` selects this default; `PLAYBACK_SPEED` applies only to legacy batches. Existing 1.3× reels retain their files, playback and delivery history.

## Run locally

This project path has a trailing space. Quote it in shell commands.

```sh
cd '/Users/paraspingale/Desktop/Projects/videogeneration '
uv sync --extra voice
cd renderer
npm ci
cd ..
uv run --extra voice reel-factory doctor
uv run --extra voice reel-factory generate --seed-eda --voice kokoro
uv run --extra voice reel-factory status
```

The curated EDA seed batch is an explicit offline content fixture. It retrieves real documentation, uses authored scripts and calculated examples, synthesizes real audio, transcribes it, renders real MP4s and runs export QA. It does not demonstrate Gemini-generated scripts.

Without `--seed-eda`, content is generated through Gemini with Ollama fallback. Unknown subjects require official URLs in the Sheet. Output goes to `output/<date>/<reel-id>/`. `LocalReady` means a validated local package; only verified Google upload becomes `Ready`.

Qualification includes Gemini text generation, narrow Google authorization and refresh, four EDA deliveries and a Sheet-to-Drive Redis batch. Those eight historical deliveries remain at 1.3×. The story revision work and its measured results are recorded in TESTING.md and STORY_IMPLEMENTATION.md. The seven-day reliability trial and subjective voice comparison remain open.

## Credentials

Run `uv run --extra voice reel-factory init-config` to create a private `.env` template, then edit it locally. Never paste secrets into chat. The four Gemini keys require correct `GEMINI_PROJECT_n` values: keys from one project share quotas. Defaults use free-tier candidates; verify access in your own AI Studio project. No paid upgrade is automatic.

All four supplied keys authenticated during setup. Only slot 3 is currently enabled: its project was matched to AI Studio's Free tier and passed text-generation tests. The other keys remain stored privately; their project billing tiers were not verified in the connected account. `GEMINI_ENABLED_SLOTS` controls which slots may be called. Text generation uses the Interactions API with storage disabled and bounded request time. No billing account, trial, payment method or paid tier was activated.

The order in `GEMINI_ENABLED_SLOTS` is respected, so `3,1,2,4` keeps slot 3 primary and adds the others as fallbacks after verification. A fresh read-only check of slots 1, 2 and 4 succeeded, but their owning projects were not visible among the signed-in account's projects. Their billing tiers and generation tests remain pending; they have not been enabled. See the private `pending-gemini-fallback-verification.json` in the active state directory.

Text generation currently prefers `gemini-3.5-flash-lite`, with `gemini-3.8-flash` as the configured model fallback on the same enabled credentials. Both have a documented Free tier; no additional key slots are enabled by model fallback. This order follows the 11 December tests, where 3.8 returned HTTP 503 and exceeded a request budget while 3.5 completed the resumed batch promptly. API requests still have bounded timeouts. Content repairs retain the prior candidate and feedback across worker restarts, keyed to the topic, requirements, evidence, recent objectives and prompt/schema revisions.

For owner-only use, create a Google [Personal mode application](https://console.cloud.google.com/auth/overview/personal), then enable Drive API, Sheets API, and Picker API. Create a Web OAuth client with JavaScript origin `http://localhost:8765` and redirect URI `http://localhost:8765/callback`. Restrict the Picker key to `http://localhost:8765/*` and Picker API only. `google-setup` provides a loopback-only form when credentials are missing, or set the four Google fields locally in `.env`. Credentials and refreshed tokens are saved atomically with mode 600. Then run:

```sh
uv run --extra voice reel-factory google-setup
uv run --extra voice reel-factory worker --once
uv run --extra voice reel-factory schedule --install
```

Choose the output folder and Sheet in the setup browser. The application requests only `drive.file`, creates its own Topics/Reels/Metrics tabs, and preserves existing tabs. The current Google client is in owner-only Personal mode, which is exempt from the seven-day External Testing token expiration. Original setup credentials are retained privately in `state/` until migration verification. The supplied original folder was read-only; with your authorization the writable output folder is [Backbench Bytes](https://drive.google.com/drive/folders/1vEt0_eWXDh05ThkQkL9_a8_CxlrQDn7q). The [supplied Sheet](https://docs.google.com/spreadsheets/d/10uDAVRKzjEeKYddmIU-EPf0PVfLUdTxYeAKSpXqfwY0/edit) remains the input and status destination.

To deliver the local EDA batch after setup:

```sh
uv run --extra voice reel-factory generate --seed-eda --voice kokoro --upload
```

Add a topic in column B of `Topics`, optional instructions in C, and official source URLs in D for unfamiliar subjects. Leave the input ID blank for automatic assignment. The worker polls every five minutes while the logged-in Mac is awake, expands one topic at a time, limits delivery to four reels per Indian calendar day, and resumes interrupted jobs. Set a failed or partially failed input's status in column E to `Retry` to retry its generation or failed jobs. Archived reference jobs are retained but excluded from delivery. Unchanged Sheet rows are skipped during polling to conserve write quota. No Instagram posting is implemented. Remove the scheduler with `schedule --remove`; the removed plist is retained in `state/`.

For each new batch, use a **new row**: B = topic (for example `Redis`), C = optional style/learning instructions, D = optional official source URLs separated by commas or newlines. Leave A and E–G blank. Do not overwrite a completed row to request a new batch, because its input ID is retained for duplicate prevention. Once four reels have been delivered that day, additional topics wait for the next Indian calendar day. Finished links appear in `Reels`; no message in this chat or terminal command is needed for normal intake.

The scheduler is installed and its real startup poll exited successfully. macOS blocks a background LaunchAgent from accessing this Desktop project directly, so `schedule --install` deploys a private runtime to `~/Library/Application Support/Backbench Bytes/app`. The active database, output packages, tokens and logs live there. `REEL_FACTORY_STATE_DIR` and `REEL_FACTORY_OUTPUT_DIR` make source-project commands use the same database and worker lock. The original Desktop outputs and state were preserved. Run `schedule --install` again after source changes to redeploy them. No broad disk-access permission is required by this deployment.

## Voice and quality

For story-v2, `--voice auto` selects local Kokoro, keeping the established male voice and avoiding voice API requests. Its engine speed is adjusted through bounded resynthesis; the finished reel stays at 1×. Legacy auto mode tries Gemini (when configured), optional local Qwen, then Kokoro. Explicit alternative providers still need to meet the story timing checks. Providers and measured pacing are recorded in output metadata. Compare actual samples with `benchmark --providers kokoro`.

The baseline aligns canonical script words to Faster Whisper timestamps, interpolating unmatched words. It preserves written terminology. ASR mismatch >22% fails; number spellings are normalized for comparison. It is not equivalent to a dedicated forced aligner. Default ASR is small.en. Models download on first use. Rendered stereo audio receives a final two-pass normalization so mono-to-stereo conversion does not change the loudness target.

Music and scene-change chimes are original procedural audio; no downloaded samples are required. Their source and CC0 declaration are included in each package.

Automated checks cover full decode, dimensions, H.264/AAC, fps, duration, text overflow, narration mismatch and loudness. They cannot prove technical correctness or voice appeal. Inspect early outputs at phone size. No production approval step is required.

```sh
uv run --extra voice pytest -q
uv run --extra voice reel-factory verify
cd renderer
npx tsc --noEmit
npm run dev
```

## Output and recovery

Each package includes MP4, thumbnail, narration, caption, storyboard, source metadata, captions, QA report, hashes and audio license. Intermediate scene PNGs aid inspection. Credentials, database, outputs, model artifacts and render assets are excluded from Git. Validated packages are reused only if their hashes and script revision match. Jobs with failed QA are never uploaded. Failed jobs can be retried with `retry <job-id>`; authentication failures preserve local outputs.

To create the authored story revisions of an existing four-reel EDA batch, use `reel-factory revise <input-id> --render-local`. This creates a linked revision batch and Sheet row once, preserves all original jobs, and renders validated local previews. The normal worker saves them to Drive when the daily allowance permits. Running the command again reuses the revision rather than making duplicates.

See `IMPLEMENTATION.md` and `STORY_IMPLEMENTATION.md` for phase gates, and `TESTING.md` for the measured verification record.

Heavy stages are serialized by the worker lock. Run `draft` and voice benchmarks separately from rendering to avoid memory contention on a 16 GB Mac. `draft --count 1` exercises actual research and Gemini/Ollama writing without producing extra videos.
# VideoGen
