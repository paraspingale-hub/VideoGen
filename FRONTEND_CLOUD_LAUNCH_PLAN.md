# Frontend and Cloud Launch Plan

## Goal

Turn Backbench Bytes into a polished, trustworthy hosted product that helps a new customer understand the result, connect their own AI provider key safely, create more than four reels when their provider and account allow it, and manage finished videos from one responsive workspace.

This is a plan only. It does not change application code. The existing [CLOUD_HOSTING_PLAN.md](CLOUD_HOSTING_PLAN.md) remains the source for cloud runtime, database, worker, object storage, and deployment decisions; this plan adds the product and frontend work that needs to sit on top of that foundation.

## Current product evidence

- The app is a single-page FastAPI dashboard served from `reel_factory/web/static/`, with Create reels, My reels, and System status sections.
- The main action is hard-coded as “Create 4 reels.” The backend dashboard reports a daily allowance, and `reel_factory/pipeline.py` holds work after `DAILY_LIMIT` is reached. Removing a label or changing only the page would leave the actual cap in place.
- Generation setup currently centers on the owner’s environment-configured Gemini keys and a local Google Drive/Sheets flow. It does not provide customer accounts or customer-managed provider keys.
- The current system-status page exposes local machine/worker and Google integration details, which do not map cleanly to a hosted customer workspace.
- This is a serious video workflow, not a static marketing site: queue state, progress, playback, download, retry, and failure recovery all need to remain clear during long-running generation.

## Product decisions to use for the first public version

1. **First release audience:** authenticated individual creators in a small private pilot, then open sign-up after security, billing/cost, and abuse controls are ready.
2. **Provider setup:** bring-your-own-key (BYOK) for the first supported generation provider. Clearly explain what the key enables, where it is used, and how to remove it. Never ask users to paste keys into a topic prompt or ordinary support message.
3. **Reel count:** remove the fixed four-reels-per-day product cap. Let customers choose a batch size and submit again while their own provider quota, account-level spend controls, and fair-use controls permit it. Offer optional customer-set spending limits and a visible usage history. Do not market this as unlimited free rendering.
4. **Google integration:** keep Drive/Sheets optional. The hosted library and signed downloads are the default path; customers can connect Google only if that integration ships in the pilot.
5. **Brand and promise:** retain the Backbench Bytes name and set expectations using real output examples, sample scripts, supported topics, and honest typical processing times based on measured hosted runs.

## Customer journey

1. A landing page explains the outcome in a sentence, shows several real vertical examples, and offers a primary “Create your first reels” action.
2. A short sign-up flow creates an account and introduces a sample project without requesting a key before the user understands why it is needed.
3. A provider connection screen explains the key’s purpose, required provider permissions, storage and deletion behavior, then offers a server-side connection test with clear success or actionable failure feedback.
4. The creator enters a topic, chooses reel count and style, and sees source requirements plus a plain-language usage estimate or provider-quota note before submitting.
5. Submission returns immediately to a project page. Each reel has a persistent status, meaningful stage, expected next action, and cancel/retry behavior where supported.
6. The user previews the reel, reviews its sources, and downloads or shares it. The library remains available after refresh and sign-in on another device.
7. Account settings let the user rotate/remove keys, set spend controls, export/delete their work, and disconnect optional integrations.

## Phased plan and acceptance criteria

### Phase 0 — Lock the launch promise and user flow

- Write the initial target customer, supported providers, included generation features, data retention, key handling, and public pricing/cost explanation.
- Choose supported reel counts and maximum batch size. The app can accept repeated batches without the old daily four-reel gate; provider rate limits, customer spend controls, service capacity and abuse controls remain enforceable.
- Decide whether the first public version uses BYOK only or also offers platform-paid generation. Keep these models distinct in the UI and accounting.
- Map first visit through signup, key connection, generation, library, download, and account deletion.

**Acceptance:** one approved journey and pricing/cost statement; explicit provider list and batch-size policy; documented retention and key deletion behavior; no claim of unlimited free use.

### Phase 1 — Visual direction and marketing entry point

- Establish a consistent type scale, color system, spacing, icon style, button hierarchy, focus states, and reusable responsive components.
- Build a conversion-focused landing page with clear product value, real sample reels, short feature proof, a simple “how it works,” supported output details, privacy/key-handling summary, and one primary call to action.
- Add a demo mode with representative sample content so prospects can inspect quality before signup or key setup.
- Make mobile the primary design constraint for vertical video previews and creation; support desktop/tablet without stretched controls or excessive empty space.
- Use real generated assets and product screenshots; avoid fabricated usage counts, testimonials, customer logos, or performance claims.

**Acceptance:** a new visitor can explain what the product creates, see representative quality, understand the next step, and reach signup from phone and desktop. Keyboard navigation, readable contrast, reduced-motion behavior, and accessible labels work across the landing page.

### Phase 2 — Account onboarding and BYOK trust flow

- Add hosted account identity and session handling as specified in the cloud hosting plan.
- Create a provider setup page with plain-language purpose, provider documentation links, a masked key field, “Test connection,” key status, rotation, and removal controls.
- Send secrets only over HTTPS to the authenticated backend. Store them encrypted using a managed key/secrets service, scope access to the owning account, and never put raw keys in HTML, browser storage, analytics, logs, error traces, or URLs.
- Show only a masked suffix or connection status after save. Make clear whether the key is retained, what requests may be sent to the provider, and how removal affects queued jobs.
- Fail closed when a key is invalid, revoked, over quota, or missing required permissions; show a specific next step without exposing the secret.
- Add audit events for connection, replacement, use, and removal without recording the credential value.

**Acceptance:** a user can add, test, rotate, and remove their own key; a second account cannot read or use it; logs and analytics contain no credential; deletion and provider failures have clear behavior.

### Phase 3 — Creation studio and removal of the four-reel cap

- Replace “Create 4 reels” with a batch-size selector and clear defaults. Allow repeated submissions while account, provider, and service controls permit them.
- Remove the fixed `DAILY_LIMIT=4` gating behavior from the generation path, queue scheduling, dashboard API response, and quota messaging. Update related retry/revision paths and documentation so no hidden four-per-day gate remains.
- Retain enforceable controls that address actual resource and abuse risks: user-configured spend ceiling, provider quota/rate-limit responses, maximum batch size, maximum render duration/output size, bounded concurrency, queue backpressure, account verification, and service kill switch.
- Where provider data supports it, show an estimated cost before submission and actual provider usage after completion. Label estimates as estimates and show provider quota failures accurately. For providers without reliable cost data, show “usage depends on your provider plan” instead of inventing a price.
- Explain whether failed reels consume provider usage and which stages are resumable. Keep submissions idempotent so double-clicks and network retries do not create duplicate batches.
- Keep the main path short: topic first, batch size next, optional style/sources behind a progressive disclosure control, visible submit status.

**Acceptance:** selecting a supported count above four can be queued and completed without a daily-four rejection; repeated batches work; provider exhaustion and user spend controls stop or pause work with clear messaging; no fixed daily-four checks remain in UI or worker logic.

### Phase 4 — Customer workspace and generation states

- Replace the local dashboard framing with a signed-in workspace: Create, Projects/Jobs, Reel library, and Account/Usage.
- Design explicit states for queued, researching, scripting, voice, rendering, quality check, ready, paused, failed, cancelled, and provider-action-needed. Show timestamps and actionable error recovery.
- Support project search and filters, reel preview, source/script/caption inspection, downloads, and retry. Preserve status and results across refreshes and devices.
- Make progress honest: display actual server-side stage updates and avoid fabricated percent-complete values when the worker cannot measure them.
- Provide a useful empty state with a sample reel and first-action guidance, plus skeleton and offline states.
- Add accessible media controls, touch-friendly actions, responsive video cards, and confirmation for destructive delete actions.

**Acceptance:** a user can submit, leave, return on another device, find the same job and watch/download the finished artifact; failures explain a next step; progress never depends on an open browser tab.

### Phase 5 — Account controls, privacy, and launch readiness

- Add usage history, customer-set spend controls, API-key management, data export/deletion, and optional Google connection management.
- Publish a concise privacy notice describing the data sent to AI providers/source sites, how credentials are protected, artifact retention, and whether outputs are private or shareable.
- Add rate limits, account verification, bot/abuse controls, prompt/source restrictions, reporting/contact path, and service-wide stop controls before open sign-up.
- Instrument funnel and reliability events with privacy-preserving analytics: landing-to-signup, key setup completion, first successful reel, generation failure by stage, time-to-first-preview, and returning creator rate. Do not capture keys, full prompts, or source content in analytics by default.
- Validate licensing, provider terms, and storage/egress costs for the chosen commercial use.

**Acceptance:** the owner can revoke provider access and delete account data; users can see and control usage; support can diagnose failures without secret access; a documented rollback/kill procedure exists.

### Phase 6 — Private pilot and public release gate

- Deploy the authenticated hosted flow to staging using the architecture and gates in `CLOUD_HOSTING_PLAN.md`.
- Run a capped pilot with varied topics, batch counts, provider quota failures, retries, cancellation, refresh/device changes, and mobile usage.
- Review real generation times, per-reel provider usage, render CPU/RAM, artifact storage, download egress, and failure/retry rates. Adjust defaults and explanatory copy using these measurements.
- Fix high-friction steps identified by pilot users before open signup; verify recovery, deletion, and key removal end to end.

**Acceptance:** end-to-end checklist passes; pilot users can safely connect and revoke keys; batches above four work within configured controls; measured cost and capacity fit an explicit operating budget; support, privacy, and incident procedures are ready.

## Frontend quality bar

- Responsive at 360 px wide through large desktop, with no horizontal overflow.
- Keyboard-only completion of signup, key setup, create, preview, and download flows; visible focus and semantic labels.
- WCAG AA contrast for text and essential controls; status is conveyed by text/icon as well as color.
- Loading, empty, validation, offline, success, quota, provider-error, and destructive-action states are designed and consistent.
- Performance budget for initial dashboard assets and lazy loading for video thumbnails/previews; avoid loading every MP4 into the library view.
- Realistic accessible copy: no guarantee of exact generation time, provider quota, factual perfection, or unlimited service capacity.

## Scope boundary

“Remove the daily 4 reels limit” means removing this product’s fixed daily-four allowance. It does not guarantee unlimited provider API quota, free model usage, or unlimited cloud compute. For a customer-facing service, the safe replacement is customer-controlled spend plus transparent provider quota behavior and service-level capacity/abuse protections, with any optional platform-funded tier priced and capped separately.

## Repository evidence to revisit during implementation

- Frontend: `reel_factory/web/static/index.html`, `style.css`, and `app.js`.
- Hosted API and current local-only assumptions: `reel_factory/web/app.py`, `service.py`, `security.py`, and `launcher.py`.
- Daily allowance gate: `reel_factory/pipeline.py`, `reel_factory/web/service.py`, and the `DAILY_LIMIT` setting.
- Existing cloud architecture and deployment gates: `CLOUD_HOSTING_PLAN.md`.
