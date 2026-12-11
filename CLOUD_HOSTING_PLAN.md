# Cloud Hosting Plan

## Goal and scope

Make Backbench Bytes reachable from a public HTTPS URL, with a small, owner-controlled pilot that can accept a topic, create a reel, show its status, and let the owner download the result. Keep a zero-cost deployment goal, but treat free-tier quotas as a best-effort ceiling rather than a promise of uninterrupted, unlimited video generation.

This plan assumes the first online release is for the project owner or a small trusted group. Users bring their own supported AI provider key, so the product should not enforce the current four-reels-per-day quota. A public service still needs abuse and infrastructure safeguards: BYO keys pay the provider for calls made with those keys, but do not pay for the host's CPU, memory, storage, or video downloads.

## What the repository does today

- `reel_factory/web/` serves a FastAPI dashboard and static frontend. The dashboard is explicitly local: the launcher binds to `127.0.0.1`; middleware only permits localhost Host and Origin values, and unsafe requests use a process-local CSRF token.
- Web submissions are written to the Google Sheets `Topics` queue. Google OAuth reconnect opens a local browser flow at `localhost:8765`. The dashboard can kick a macOS LaunchAgent worker through `launchctl`.
- The worker stores job state in SQLite and outputs under local directories. SQLite uses WAL and file locks; generated packages and intermediate assets are addressed by local filesystem paths.
- A job performs research, Gemini/Ollama writing, voice synthesis, Faster-Whisper transcription, FFmpeg audio work, a Node/Remotion render, and QA. Kokoro and Whisper can download model assets. The README identifies this as a local-first application with a macOS scheduled runtime.
- The current worker enforces `DAILY_LIMIT=4`, and dashboard/status copy assumes four reels per batch. The hosted product requirement is to remove this daily reel quota and make the user's provider key/quota the limit for AI calls.
- Current deployment is therefore not a matter of changing the bind address alone: the web process, queue, worker, OAuth flow, filesystem, and resource profile all need cloud-compatible behavior.

## Recommended first deployment shape

Use a containerized, single-region pilot with separate request handling and background generation:

1. **Web/API service:** FastAPI on Cloud Run, listening on `0.0.0.0:$PORT`. It authenticates the owner, accepts a job, stores it, and returns a job ID immediately.
2. **Durable job state:** managed PostgreSQL for users, submissions, status, retries, and quota accounting. Replace SQLite/WAL and `fcntl` coordination for hosted mode.
3. **Worker:** an explicitly launched Cloud Run Job for each queued generation (or a managed queue plus worker once needed). Do not run video generation inside an HTTP request or in a scale-to-zero web process.
4. **Artifact storage:** object storage for final MP4s, thumbnails, and only the metadata/intermediates required for resume or debugging. Store object keys in the database and issue short-lived signed download URLs. Do not use container-local files for durable artifacts.
5. **Static assets:** continue serving the small dashboard assets from the app initially; a separate static host/CDN is optional and does not solve the backend or render workload.

Cloud Run is a reasonable first experiment because its published free usage includes monthly request, CPU, and memory allowances and its Jobs support batch work. It is not a guarantee that this pipeline costs $0: build/artifact storage, outbound video transfer, API usage, and any usage beyond allowances can be billed. Use budget alerts and hard application limits; alerts are not a hard spending cap. Free web hosting such as Render can be useful for a preview, but its free service sleeps and has ephemeral storage, which rules it out for this app's SQLite and video artifacts without external persistence. Cloudflare Workers are appropriate for a thin frontend/API edge, not this Python/FFmpeg/Remotion rendering workload.

## Required changes

### 1. Establish a cloud runtime and reproducible image

- Add a production container build that pins the Python and Node runtimes, installs FFmpeg/FFprobe and Chromium/system libraries required by Remotion, and installs locked Python/npm dependencies.
- Keep renderer build assets separate from generated job assets. Build the renderer bundle once into the image; avoid running `npm ci` or downloading packages for every job.
- Make startup read `PORT`, bind to `0.0.0.0`, expose health/readiness endpoints, handle SIGTERM, and avoid the macOS launcher path in cloud mode.
- Add explicit deployment settings for region, max instances, concurrency, request timeout, job timeout, memory/CPU, and allowed origins. Start with one worker at a time.
- Check that container size, model downloads, and cold-start time fit the chosen host. Prefer a supported external voice/transcription provider for the pilot if bundling/downloading local models makes free-tier cold starts or memory impractical; keep a local-model option for self-hosting.

### 2. Replace local-only access assumptions

- Add owner authentication before exposing the dashboard or API. Do not consider a public URL plus hidden URL as access control.
- Replace hard-coded localhost Host/Origin checks with an explicit HTTPS origin allowlist and trusted-proxy configuration. Preserve CSRF protection for cookie-based sessions, set secure cookies, and rate-limit login and job creation.
- Validate all proxy headers and production hostnames. Set security headers based on the deployed origin, and ensure media downloads require an authorized job owner.
- Remove or disable public access to worker-run and Google reconnect controls unless authenticated and explicitly authorized.
- Do not impose a fixed daily reel quota. Add per-user provider-key ownership and usage visibility so AI request limits/errors come from the user's provider account. Keep abuse and host protection separate: authenticate accounts, apply request/queue/concurrency controls, cap maximum duration/resolution and retained storage, and use fair-use or suspension controls if a user overloads shared infrastructure. Keep the existing SSRF/public-HTTPS source restrictions and test them behind the cloud proxy.

### 3. Make the job path durable and asynchronous

- Replace the current dashboard-to-Sheets-to-local-worker coupling for hosted jobs with an API submission persisted transactionally to the database and then queued. Google Sheets should become an optional integration, not the primary queue or job database.
- Move rendering outside request handlers. Return `202 Accepted` plus a job ID, surface real persisted progress, and make retries idempotent.
- Add worker leases/heartbeats, bounded retries with backoff, cancellation, stale-job recovery, and a global concurrency limit. Ensure a container restart resumes from durable checkpoints rather than marking work complete based on local files.
- Replace direct `subprocess`/`launchctl` management with a cloud job launcher/queue adapter. Keep a local adapter so the existing local workflow remains useful.
- Track provider quota and daily usage per deployment/user; fail gracefully when a model provider returns 429 or quota exhaustion.
- Remove the global `DAILY_LIMIT` gate from hosted generation and update all dashboard messages that say four reels. If the local workflow still needs its existing allowance, make that behavior an explicit local-only setting rather than sharing a hosted cap. Show provider quota/rate-limit errors without treating them as an app-wide daily cap.
- Support per-user Bring Your Own Key (BYOK): store keys encrypted with a managed key/secret system, scope each key to its account, redact it from logs, allow replacement/deletion, and never send it to the browser after saving. Define which AI calls use the user's key (script/revision, voice, or both); do not silently fall back to the operator's key or local model when the user's key is exhausted.

### 4. Move state and media off ephemeral disk

- Introduce storage interfaces so local paths remain supported in local mode while hosted mode uses PostgreSQL and object storage.
- Update pipeline checkpoints and package validation to work with object keys or downloaded temporary job workspaces. Ensure temporary data is deleted after a job, including failed/cancelled jobs.
- Persist only required inputs, structured specs, status/events, and artifact references in the database. Set lifecycle rules for intermediate files and expiration policy for final videos.
- Add backup/export and restore procedures for database metadata. Decide retention and deletion behavior before accepting outside users.

### 5. Separate credentials and integrations

- Store Gemini and Google credentials in the platform secret manager, never in `.env` baked into the image or checked into source control.
- Redesign Google authorization for a hosted HTTPS redirect URI and authorized origins. The current localhost setup/reconnect flow cannot work on a remote service. Use one server-side owner connection or per-user OAuth with encrypted refresh tokens; do not let a browser supply Google tokens.
- Decide whether Sheets/Drive delivery is part of the first pilot. If not, disable it and deliver through authorized object-storage downloads. If enabled, isolate Google Drive/Sheets failures from job generation and validate consent, scopes, token refresh, revocation, and tenant ownership.
- Keep provider secrets server-side and rotate any credential that was accidentally exposed. Configure separate development and production credentials.

### 6. Protect operations, cost, and generated content

- Add structured, redacted logs and metrics for queue depth, job stage durations, render failures, provider calls, bytes stored/transferred, and quota use. Never log API keys, OAuth tokens, or full private prompts by default.
- Do not add a fixed daily reel quota. Protect shared hosting with bounded concurrency, queue length, maximum video duration/output size, artifact retention, and host budget controls. Make any fair-use or temporary-pause policy visible to users.
- Add a manual kill switch for new submissions and worker execution. Alert on unexpected job volume, high error rates, storage growth, and approaching budget/quota thresholds.
- Add a privacy notice describing topic/source text sent to AI and source websites, artifact retention, and whether generated videos are private or shareable. Add a clear delete flow for the owner.
- Review Remotion's current licensing terms for the actual operator and commercial setting before publishing a service that lets other people generate videos.

## Phased work and gates

### Phase 0 — Choose the first online product

Decide whether the release is (A) a read-only public showcase with sample reels, (B) an owner-only authenticated generator, or (C) a public multi-user generator. The recommended first product is **B**, with BYO provider keys and no fixed daily reel quota. Decide whether Google Sheets/Drive stays in the first pilot, which generation stages consume the user's key, and how long cloud-generated videos are retained.

**Gate:** one documented user flow, data-retention rule, provider-key policy, and infrastructure fair-use/concurrency policy. No four-per-day hosted quota.

### Phase 1 — Cloud compatibility foundation

Introduce environment-based host/port/origin configuration, cloud startup and health checks, a production container, and local/cloud adapters for job launching and artifact storage. Do not change the default local workflow. Inventory model/license requirements and measure cold start, peak RAM, disk, and render duration on a representative reel.

**Gate:** image builds from a clean checkout; health check succeeds; one container can render and validate a reel within selected job limits; local generation still works.

### Phase 2 — Hosted identity, queue, and persistence

Add owner login, authorization on every job/artifact endpoint, PostgreSQL job state, durable queueing, idempotent submissions, and a separate worker job. Migrate dashboard status and retry flows to persisted state. Keep Google integration disabled until its hosted OAuth design is qualified.

**Gate:** authenticated user can submit once, refresh/reopen the page and see the same job, restart web/worker processes without losing state, and cannot access another user's jobs.

### Phase 3 — Artifact storage and cost controls

Write final artifacts to object storage; serve signed, authorized downloads. Add cleanup/retention, concurrency controls, budget alerts, logs, and operational stop switches. Confirm user provider keys are encrypted and secrets are configured outside the image. Protect shared infrastructure without a fixed daily reel cap.

**Gate:** deploy/restart does not lose completed videos; expired links stop working; deletion removes records and objects per policy; provider errors, queue/concurrency controls, and host budget are observable and enforced.

### Phase 4 — Private pilot and deployment hardening

Deploy to a staging URL first. Verify HTTPS, authentication, owner access, SSRF protections, submission/retry/cancel, worker restart recovery, Google flow if enabled, output playback/download, backups, and cold-start behavior. Run a small pilot with no daily reel cap but bounded concurrency, and review actual per-reel CPU time, memory, provider/API use, egress, and failure rates.

**Gate:** manual end-to-end acceptance checklist passes, a restore from backup is demonstrated, and measured usage fits the chosen free allowances or an explicit monthly budget.

### Phase 5 — Public launch (only if desired)

Add abuse prevention (email verification, CAPTCHA or equivalent, per-user request and concurrency controls, source and prompt limits, moderation/reporting, rate limits), privacy/terms, data deletion, support/incident process, and stronger monitoring. Do not add a fixed daily reel quota. Reassess provider licensing and whether a paid worker/storage tier is required. Anonymous public access should remain disabled until these controls are in place.

**Gate:** security and abuse review passes, the cost ceiling is explicit, and an operator can disable generation and recover data.

## Free-tier reality and recommended decision

- A static read-only showcase can stay free most easily because it does not run video generation.
- An owner-only pilot can be attempted on Cloud Run's free allowances, but local voice models, Whisper, Chromium/Remotion rendering, generated MP4 storage, external APIs, and video downloads may consume those allowances quickly. The pipeline must run as asynchronous jobs and be measured before promising free usage.
- BYO provider keys can shift eligible AI API charges and provider quotas to each user, but they do not make app hosting, video rendering, or artifact storage free. Do not advertise unlimited generation at $0. For a no-daily-cap product, enforce infrastructure fairness through bounded concurrency, a bounded queue, maximum render duration/output size, storage retention, and host budget controls; communicate temporary queue pauses or fair-use restrictions clearly.
- A public generator cannot honestly be promised as unlimited or continuously available at $0. Keep the first hosted version private while measuring per-reel infrastructure use; do not restore the four-per-day cap as a substitute for infrastructure budgeting.
- Avoid using Render's free web service as the only host for this app: it sleeps after inactivity and loses local filesystem changes on spin-down/restart. Avoid putting rendering into a Cloudflare Worker; its free CPU budget is intended for short request logic.

## Current workspace note

At plan creation, the checkout already contains many modified and untracked files. Treat those as existing user work. The hosting implementation should begin only after reviewing the current diff and agreeing on the Phase 0 product choice; this plan file does not modify application code.

## Current provider references

- [Cloud Run pricing and free allowance](https://cloud.google.com/run/pricing)
- [Cloud Run Jobs task timeout](https://docs.cloud.google.com/run/docs/configuring/task-timeout)
- [Render free instance limitations](https://render.com/docs/free)
- [Cloudflare Workers CPU limits](https://developers.cloudflare.com/workers/platform/limits/)
- [Remotion license FAQ](https://www.remotion.dev/docs/license/faq)
