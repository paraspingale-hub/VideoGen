# Verified implementation record — 5 December 2026

## Four actual EDA videos

All files are under `output/2026-12-05/`. Every video is 1080×1920, 30 fps, H.264/yuv420p with AAC audio. Each is 45.013 seconds. The run used real Kokoro am_fenrir male narration, real small.en ASR, frame-driven Remotion animation, highlighted canonical captions, original procedural music/chimes, and FFmpeg export/validation.

| Job | Subject | Size (decimal MB) | Final LUFS | True peak dBTP | Result |
|---|---|---:|---:|---:|---|
| eda-seed-v1-01 | EDA overview | 2.87 | -16.03 | -2.77 | LocalReady / PASS |
| eda-seed-v1-02 | Missing does not mean zero | 2.93 | -16.03 | -3.22 | LocalReady / PASS |
| eda-seed-v1-03 | Mean, median, and outliers | 2.86 | -16.02 | -2.91 | LocalReady / PASS |
| eda-seed-v1-04 | Correlation versus causation | 2.86 | -16.02 | -3.11 | LocalReady / PASS |

Machine-readable reports are `qa-report.json`, `layout-report.json`, `manifest.json`, and `transcript.json` inside each package. Full decoding succeeded. Layout checks run inside actual rendered frames. Representative frames from all twenty scenes were visually inspected in `state/eda-contact-sheet.png`; the first reel's individual frames were also inspected at full resolution. This is visual inspection plus audio signal/ASR checks, not a claim that a human listened to and rated the voices.

The test batch uses authored, source-supported EDA seed scripts and calculated synthetic data. It tests the production path from documentation retrieval through packaged MP4, not Gemini-generated scripts. Sources include the NIST EDA introduction, outlier detection and scatter-plot guidance, plus pandas missing-data documentation. Sources and retrieval hashes are packaged with each reel.

## Regression checks

`uv run --extra voice pytest -q`: **12 passed**.

Coverage includes duplicate polling, persisted recovery state, invented source rejection, invalid timing/captions, canonical caption spelling, changed-file checkpoint invalidation, shared-project quota cooldown, explicit missing authorization, idempotent/checksum-verified mocked uploads with manifest last, four-per-day limits across polls, trusted evidence attachment, and bounded critic repairs.

Python Ruff checks and TypeScript `tsc --noEmit` pass. `npm audit` reports zero known vulnerabilities after fixing vulnerable transitive ws and updating Zod. All six custom SKILL.md files pass the skill validator. Official Remotion development instructions are vendored in this project; these have not been installed globally into the user's personal skills.

## Recovery and fixes demonstrated

- Kokoro initially delivered some scripts too fast; a slower voice preset and measured pitch-preserving pacing now produce natural-length timelines.
- Faster Whisper/PyAV decoding incompatibility was reproduced and avoided by explicit FFmpeg decoding to a float waveform.
- The project's literal trailing space broke normal editable-package path loading; exact editable mapping fixes command-line imports.
- Programmatic bundling under the extra TypeScript loader failed; native TypeScript support and the configured Rspack bundler render correctly.
- The missing-value example now shows an unknown observation as `?`, not zero.
- Weather is drawn as a branching cause diagram, not a causal chain through ice cream.
- Text QA caught an overflowing bar label; the label cell was widened and reel two rerendered.
- Final stereo loudness initially differed from normalized mono narration; two-pass final normalization fixes all four exports.
- A second generation command reused the same four validated packages in under a second, retained four database jobs, and did not rerender.
- Starting a second worker during production was rejected by the lock.

The recorded ~31–33 second successful render-stage timings for reels one/two reused narration and downloaded models; these are not cold end-to-end benchmarks. No seven-day reliability result or audience performance is claimed.

## Integration gates

At the initial 5 December checkpoint, Gemini keys and Google authorization were absent, and only the local fixture was qualified. The live integration results below supersede those setup gates. Mocked Google tests alone are not a substitute for these checks.

Kokoro produced all five benchmark passages; timings are in `state/benchmark/results.json`. Gemini/Qwen voice comparison and the dedicated MLX forced aligner remain unqualified. The active baseline uses ASR edit alignment with interpolation for unmatched words.

Live local Qwen writing did not qualify. A full structured draft through the installed 4B model did not complete promptly and was cancelled. A second test with the 9B model, streaming and a 120-second wall-time budget, ended with the expected ProviderUnavailable timeout and did not queue or deliver a draft. The adapter defaults to a configurable 180-second budget and bounded output tokens. This verifies failure containment, not successful fallback writing. Configure Gemini keys before relying on automatic topic expansion and writing; verify live generated scripts before declaring the whole automation production-ready.

## Live Google and EDA integration — 6 December 2026

All four supplied Gemini keys authenticated against model listing. Key slot 3 was matched to project `gen-lang-client-0456911648`, visibly on AI Studio's Free tier, and passed both an actual text response and schema-constrained JSON through the Interactions API. Only that verified slot is enabled. The other three keys remain private and disabled until their project billing tiers are verified. Legacy generateContent text calls timed out; the text adapter now uses the current Interactions endpoint, API revision 2026-05-20, with response storage disabled and bounded request times.

The first Google External Testing setup was retained as a private backup. The active Web OAuth client is now in project `compact-scene-516904-t9`, user type **Personal**, bound to the original creator only. Drive, Sheets and Picker APIs are enabled. The localhost origin/callback are the only authorized application endpoints; the Picker key is restricted to localhost and Picker API. Actual OAuth consent, selection of the existing Sheet, readable/writable destination validation and refresh-token exchange succeeded. Credential/configuration files have mode 600. Both setup projects were visibly unlinked from billing accounts; no trial, payment method, Scaled tier or paid Gemini upgrade was activated.

The originally supplied folder was read-only for the connected account. With the user's explicit choice, the writable destination became the owned Backbench Bytes folder `1vEt0_eWXDh05ThkQkL9_a8_CxlrQDn7q`. The supplied Sheet `10uDAVRKzjEeKYddmIU-EPf0PVfLUdTxYeAKSpXqfwY0` remains the input/status destination. Sheet1 was preserved, with Topics/Reels/Metrics added. Superseded test uploads were preserved in a named setup-test archive, rather than deleted.

The live input ID is `eda-live-20261206`. Gemini generated a four-reel draft from the actual Sheet input and official evidence. The pilot required editorial corrections: simpler explanations, sum-versus-mean wording, limiting the median statement to the illustrated example, and removal of invented quantitative causal-proof bars. This was a supervised qualification run, not evidence that every future topic succeeds unattended. Those findings led to application-owned CTA insertion, repairs that retain the prior draft, dynamic table rows, explicit scatter-axis and fork contracts, and a deterministic check that bar values occur in narration or table data. Content candidates and qualification corrections are preserved in `state/drafts/` and `state/live-eda-editorial-review.json`.

| Live job | Subject | Size bytes | Final LUFS | Peak dBTP | Normalized WER | Delivery |
|---|---|---:|---:|---:|---:|---|
| eda-live-20261206-01 | EDA before modeling | 2,925,000 | -16.02 | -2.71 | 2.00% | Ready |
| eda-live-20261206-02 | Missing versus zero | 2,919,527 | -16.02 | -3.01 | 0.97% | Ready |
| eda-live-20261206-03 | Mean, median and extremes | 2,812,538 | -16.03 | -3.18 | 0.00% | Ready |
| eda-live-20261206-04 | Correlation versus cause | 2,886,900 | -16.02 | -2.93 | 3.96% | Ready |

All four exports are 45.013 seconds, 1080×1920, 30 fps, H.264/yuv420p/AAC, with all **14 QA checks passing**. They use Kokoro am_fenrir narration; engine speed was adjusted to 0.85 where necessary before bounded final pacing. All sixteen scene frames were inspected as a contact sheet; the corrected table, shared-cause fork and final correlation comparison were also inspected individually. This is visual and signal/ASR verification, not a human listening-quality rating.

Each delivered reel contains ten files including its completion manifest. All **40 Drive files** were listed and their MD5 checksums matched the local packages; remote manifest bytes matched the local manifests exactly. The Topics input and all four live Reels rows read back as Ready. The audit is saved in `state/live-delivery-audit.json`. A subsequent real worker cycle exited successfully without adding jobs or regenerating content; the database retained four archived reference jobs and four delivered live jobs.

Current regression result: **20 passed**, with Ruff checks/formatting and TypeScript checks passing. Added coverage includes exact CTA ownership, previous-draft repair context, unsupported quantitative visuals, visual schema constraints, private configuration preservation, daily planning limits, archived-reference exclusion and preservation of Sheet creation timestamps. The seven-day unattended run, Gemini/Qwen voice comparisons and dedicated forced alignment remain unqualified.

### Background worker deployment

The initial LaunchAgent attempted to run directly from Desktop and exited 126 with macOS `Operation not permitted`. The scheduler now deploys the application, locked dependencies, renderer and private data to `~/Library/Application Support/Backbench Bytes/app`. SQLite was migrated using its backup API, local package paths were updated, and the Desktop originals were preserved. Source commands and the deployed worker share the same configured state directory and file lock. The installed LaunchAgent has a 300-second interval; its actual first run from the new location exited **0** after polling the real destinations. Runtime `doctor` checks pass. This is a verified startup/poll, not a seven-day uptime or future-topic success result.

## Live recovery and pace qualification — 11 December 2026

A new blank-ID row was added to the real Topics tab for **Redis fundamentals**. Intake assigned `2ffbc69f9c84`; official Redis data-store, expiration, Pub/Sub and indexing documentation supplied the evidence. The old partly failed Redis batch and duplicate failed input were archived, with the database, original specifications and packages preserved. The active state/output remain in `~/Library/Application Support/Backbench Bytes/app`.

This was a **supervised qualification run**, not an uninterrupted first-attempt success. Initial cloud generation failed, local writing exceeded its wall-time budget, and later Gemini 3.8 calls returned HTTP 503 or exceeded a request budget. Explicit Retry was exercised in the real Sheet. The critic rejected short and misleading drafts. Follow-up testing exposed model-generated schema-version increments and repeated word-count misses. The application now owns the schema version, checks all initial narration lengths, supplies exact word-count repair feedback, and saves candidates across retries. One existing generated candidate was migrated into the new checkpoint format without editing its content; its next model rewrite and review succeeded.

Current text routing prefers `gemini-3.5-flash-lite`, with `gemini-3.8-flash` as model fallback. The resumed batch rewrite completed in **6.5 seconds**, and its separate critic call in **1.1 seconds**. These are measured successful calls, not end-to-end latency promises. Both models' Free tiers were checked in [Google's pricing documentation](https://aistudio.google.com/docs/pricing). Generation still uses only verified key slot 3. Slots 1, 2 and 4 each returned HTTP 200 for read-only model listing, but their owning projects' billing tiers remain unverified and they remain disabled for generation. No billing account, payment method, trial or paid tier was activated.

Visual review found two code-label errors missed by the model critic: the cart example read `qty` without first setting it, and the JSON example split an incompletely quoted command over separately numbered lines. Both were corrected, the affected packages rerendered, and the critic instructions strengthened. Narration was not manually edited. Corrected command tokenization, JSON parsing and declared example values were checked locally; these commands were not executed against a Redis server. Critical rendered frames from all four reels were inspected, including both corrected examples, the stale-price comparison and the Pub/Sub flow.

| New live job | Lesson | Final seconds | LUFS | Peak dBTP | ASR error on final 1.3× MP4 | Delivery |
|---|---|---:|---:|---:|---:|---|
| 2ffbc69f9c84-01 | [Keys and hashes](https://drive.google.com/file/d/1bwVBkEDs8lfORhjZO2eshyWUxD5ZLmH5/view) | 34.628 | -16.05 | -2.92 | 2.14% | Ready |
| 2ffbc69f9c84-02 | [Expiration and stale cache](https://drive.google.com/file/d/1tIKnPXp7zzOxbfVLy_v66qO3fJiQd85x/view) | 34.629 | -16.04 | -2.83 | 5.04% | Ready |
| 2ffbc69f9c84-03 | [Pub/Sub is not a queue](https://drive.google.com/file/d/1Pt6ezqk0WYezf9ciqKrSTbMSXiprpuij/view) | 34.627 | -16.05 | -2.72 | 7.63% | Ready |
| 2ffbc69f9c84-04 | [Create an index before searching](https://drive.google.com/file/d/1w21-Kuhx3BrNNuIBiMQwocaR3wQ4DtFy/view) | 34.627 | -16.01 | -2.61 | 4.35% | Ready |

All new exports are 1080×1920, 30 fps, H.264/yuv420p/AAC. Speech and animation run together at **1.3×** with pitch-preserving audio processing and retimed captions. Each passes **16 export checks**, including full decode, timeline/duration, layout, caption retiming, ASR and loudness checks. A separate Faster Whisper small.en pass transcribed each final MP4 at its actual faster pace; the table reports those measured errors. This is speech-recognition evidence, not a subjective listening score.

The four existing live EDA reels were also verified at 1.3×, approximately 34.63 seconds each, with all 16 checks passing. The actual `verify` command rechecked all eight active deliveries and preserved their Ready states and all eight archived jobs. Across the eight delivered packages, all **80 Drive files** matched local MD5 checksums and all eight remote manifest files were byte-identical to their local versions. Each folder contained ten uniquely named files.

Two further real worker cycles preserved all 16 job records and all Drive file IDs, with **zero upload calls**. The first cycle synchronized the final input/reel status with two Sheet updates; the second made **zero Sheet updates**. The new Topics row and all four corresponding Reels rows read back as Ready. The unchanged-row optimization avoids spending Sheets write quota on every historical reel during idle polls.

Regression result: **32 passed**. Ruff and TypeScript checks pass. New coverage includes invalid narration-repair recovery, bounded critic rejection, source/visual preservation, actual word-length feedback, saved-candidate retry, user requirements in review, cloud model failover, PartialFailed/Retry behavior, unchanged Sheet polling, and preservation of Ready/Archived states during verification. The new batch's actual raw narration durations fit the timing bounds; its duration-repair failure branches were checked in regression tests rather than triggered again in live synthesis.

Machine-readable evidence is in the active state's `maintenance-2026-12-11/`: `final-cloud-delivery-audit.json`, `paced-speech-audit.json`, `live-poll-audit.json`, `code-example-corrections.json`, `generation-recovery.json`, `content-checkpoint-migration.json` and `other-key-readonly-verification.json`. Original 1.0× EDA exports remain in `pace-backups/original-1.0x/`.

The LaunchAgent was restored after maintenance. Its actual RunAtLoad poll completed with **last exit code 0**, one recorded run and a **300-second** interval. `scheduler-restored.json` records this check. This verifies the restored startup, not seven-day reliability.

The seven-day unattended trial, subjective voice comparison, optional Gemini/Qwen voice qualification and dedicated forced alignment remain open. The successful corrected pilot does not certify every future topic's factual accuracy or audience performance. [START_HERE.md](START_HERE.md) explains everyday operation.

## Local dashboard — 11 December 2026

The operator dashboard is installed at **http://127.0.0.1:8766** with a **Backbench Bytes.app** Desktop launcher. A separate `local.backbench-bytes.dashboard` LaunchAgent runs the local web service; the original five-minute production worker remains installed and its post-install check exited 0. The Desktop launcher was opened successfully. The dashboard uses the private Application Support runtime and the existing Sheet, database and Drive destination.

**55 tests passed**, including five real Chromium browser tests. Coverage includes stable-ID submission and concurrent duplicate prevention, recovery after an append succeeds but its response is lost, retained submissions across page reloads, unknown-topic source validation, source correction and retries, preservation of successful reels, daily allowance queuing, local preview during Google authorization failures, source/path restrictions, CSRF and Host checks, video range requests, search, keyboard focus, navigation and narrow-screen layout. Mutation tests use isolated SQLite fixtures and fake Google/worker adapters; they do not enqueue production topics or consume Gemini quota. Google reconnection dispatch is tested with a fake controller; the user's actual OAuth consent was not repeated for this UI test.

The installed dashboard was separately tested against the **eight real ready reels**. A real MP4 played in Chromium, seeking resumed playback after 15 seconds, its script loaded correctly, and the browser download's SHA256 matched the finished local MP4 exactly. Create, Library, System and Preview screens were captured; the 390-pixel mobile layout had no horizontal overflow. This audit recorded **zero page errors and zero console errors**. The production database's 16 job records, specifications, output paths and delivery dates were identical before and after installation. Source/runtime dashboard files matched, both credential files retained mode 600, only key slot 3 remained enabled, and playback stayed 1.3×.

Ruff checks and JavaScript syntax checks passed. Installation's renderer dependency check reported zero known npm vulnerabilities. Browser screenshots, the checked download and machine-readable results are retained in the active state's `dashboard-testing/` folder: `browser-live-audit.json`, `install-audit.json`, `create-desktop.png`, `library-desktop.png`, `system-desktop.png`, `video-preview.png` and `create-mobile.png`. No new four-reel production batch was created for frontend testing because today's four-reel allowance was already used.

## Story-led EDA revisions — 11 December 2026

The four jobs in `eda-live-20261206-story-v2` revise the existing live EDA batch while preserving all 16 prior job rows and their files. These are authored examples checked against retrieved NIST/pandas evidence, with a real independent Gemini critic pass. They are not presented as newly Gemini-authored scripts. Each uses one continuing student/everyday story, local Kokoro `am_fenrir`, 1× export, speech measured independently of 3.7 seconds of inserted question/reveal/CTA holds, and five scenes whose boundaries follow the actual scene audio. No global audio acceleration is used. The initial voice engine rate was repaired by resynthesis where needed.

| Revision | Example | Final seconds | Spoken WPM | Final MP4 ASR error | Export QA |
|---|---|---:|---:|---:|---|
| 01 | 120 minutes versus 2 hours | 46.677 | 142.49 | 0.00% | 21/21 pass |
| 02 | Unknown test mark versus zero | 46.144 | 142.84 | 2.83% | 21/21 pass |
| 03 | Four ₹100 meals and a ₹1,100 party order | 47.381 | 144.33 | 3.70% | 21/21 pass |
| 04 | Imagined ice cream and sunglasses sales | 46.635 | 142.57 | 0.00% | 21/21 pass |

All four are validated **LocalReady** packages under the active runtime's `output/2026-12-11/`. Today already contains four delivered Redis reels. The new EDA revisions therefore wait for the next normal daily allowance; their Drive delivery is pending. The Sheet has a distinct linked revision input and four local-ready reel rows. Existing delivered EDA/Redis previews remain valid despite the new default; a legacy EDA reel still played at its original 34.63-second duration. The offline seed fixture remains local unless explicitly uploaded; the worker prioritizes linked revisions before other pending topics.

Every rendered frame passed layout screening. Critical frames across all twenty scenes were inspected, including the numerical reveals, corrected-unit payoff, sorted bills and dashed hypothesis branches. A final visual pass enlarged the opening number, kept student colours consistent, and added a readable CTA end card. A separate small.en transcription checked each finished MP4, including its final mix and AAC encoding; the table reports those actual errors. This is signal/ASR and visual verification, not a subjective human listening score.

The installed dashboard played, sought and downloaded **all four new actual MP4s**. Each download's SHA256 matched the final local file. Script tabs worked, local readiness and pending Drive delivery appeared separately, and the 390-pixel mobile view had no horizontal overflow. The live browser recorded zero page errors. Screenshots and machine-readable results are in active `state/story-v2-testing/`: `production-audit.json`, `final-speech-audit.json`, `dashboard-audit.json`, `desktop-library.png` and `mobile-preview.png`. The source database backup and inspection frames are in `state/story-v2-backup/`.

New-generation rules now require a brief relatable opening, a continuing example, a mechanism, consequence and payoff, with actual 100–125-word validation and a maximum 22-word opening. Narration-only length repair preserves source/visual fields and spoken cue anchors. Validation feedback reports real per-scene counts. Old numeric word-count feedback is superseded on each repair. The critic receives the application's actual spoken counts rather than counting headings and captions. Invalid or ambiguous reveal anchors fail validation; an accidentally copied card label can be resolved only when its value has a single exact normalized spoken match. Drafts failing these checks are not rendered or delivered.

Final regression result: **70 passed**, including browser tests, natural-pacing failure cases, scene-bounded captions, number-timed reveals, idempotent revisions, original preservation, old-package playback, local-ready upload reuse, revision priority and the daily allowance. Ruff, TypeScript and renderer lint pass. The real Google worker cycle read back exactly one revision Topic row and four LocalReady Reels rows, made zero upload calls and zero Sheet updates on the unchanged poll, and preserved every job row. The restored LaunchAgent completed its actual startup poll with exit code **0** and a **300-second** interval. Evidence: `worker-cycle-audit.json` and `scheduler-restored.json` in `state/story-v2-testing/`.

A separate live future-topic probe used the new rules for binary search. Earlier drafts were rejected for short narration, malformed visual data, unsupported instant-performance promises and invalid reveal anchors. A later candidate passed with **100 words, five scenes, a 19-word opening and validated spoken anchors**, using verified-free slot 3. This was a text/critic probe, not an additional rendered or delivered reel. Its output is retained in `future-topic-draft.json`. The optional 3.8 model probe returned transport/503 failures; the installed preference remains 3.5 Flash-Lite with the existing 3.8 fallback. The tests demonstrate bounded recovery and screening, not a guarantee that future subjects pass on their first attempt or that a model critic finds every factual or stylistic issue. The other three credential slots remain disabled; no billing was enabled.
