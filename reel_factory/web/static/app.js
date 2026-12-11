"use strict";

const $ = (id) => document.getElementById(id);
const state = {
  snapshot: null,
  csrf: "",
  signature: "",
  batchSignature: "",
  librarySignature: "",
  preview: null,
  retry: null,
  batchFilter: null,
  refreshing: false,
  submitting: false,
  lastPayload: null,
  detailKey: null,
  detailReady: false,
};
const labels = {
  Queued: "Waiting in queue",
  Researching: "Researching & writing",
  Processing: "In progress",
  Writing: "Improving script",
  Voicing: "Creating narration",
  Rendering: "Animating",
  Validating: "Checking quality",
  Uploading: "Saving to Drive",
  Ready: "Ready",
  LocalReady: "Saved locally",
  Failed: "Needs attention",
  PartialFailed: "Some reels failed",
  NeedsSources: "Source links needed",
  NeedsAuth: "Reconnect Google",
  RetryQueued: "Retry queued",
};
const attention = new Set([
  "Failed",
  "PartialFailed",
  "NeedsSources",
  "NeedsAuth",
]);
const active = new Set([
  "Researching",
  "Writing",
  "Voicing",
  "Rendering",
  "Validating",
  "Uploading",
]);
const newId = () => crypto.randomUUID().replaceAll("-", "");
let submissionId = newId();
let toastTimer;

function el(tag, className, content) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (content !== undefined) item.textContent = content;
  return item;
}

function icon(name, className = "") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  if (className) svg.setAttribute("class", className);
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", `/static/icons.svg#${name}`);
  svg.append(use);
  return svg;
}

function hideToast() {
  const node = $("toast");
  try {
    if (node.matches(":popover-open")) node.hidePopover();
  } catch {
    /* Fallback for environments without Popover API. */
  }
  node.hidden = true;
  if (node.parentElement !== document.body) document.body.append(node);
}

function toast(message, error = false) {
  clearTimeout(toastTimer);
  const node = $("toast");
  const host = document.querySelector("dialog[open]") || document.body;
  if (node.parentElement !== host) host.append(node);
  node.textContent = message;
  node.className = `toast${error ? " error" : ""}`;
  node.hidden = false;
  try {
    if (node.showPopover) {
      if (node.matches(":popover-open")) node.hidePopover();
      node.showPopover();
    }
  } catch {
    /* Fallback for environments without Popover API. */
  }
  toastTimer = setTimeout(hideToast, 6500);
}

function sourceList(value) {
  return [
    ...new Set(
      value
        .split(/[\n,]/)
        .map((s) => s.trim())
        .filter(Boolean),
    ),
  ];
}

function setLink(node, url) {
  try {
    const parsed = new URL(url);
    if (
      parsed.protocol !== "https:" ||
      !["drive.google.com", "docs.google.com"].includes(parsed.hostname)
    ) {
      throw new Error();
    }
    node.href = parsed.href;
    node.hidden = false;
  } catch {
    node.removeAttribute("href");
    node.hidden = true;
  }
}

function fileUrl(reel, name, download = false) {
  return `/api/reels/${encodeURIComponent(reel.id)}/files/${encodeURIComponent(name)}${download ? "?download=true" : ""}`;
}

function badge(status) {
  const mode =
    status === "Ready"
      ? "good"
      : attention.has(status)
        ? "bad"
        : status === "LocalReady"
          ? ""
          : "busy";
  const item = el("span", `status-badge ${mode}`);
  item.append(
    icon(
      status === "Ready"
        ? "check"
        : attention.has(status)
          ? "activity"
          : "clock",
    ),
    document.createTextNode(labels[status] || status),
  );
  return item;
}

function formatDate(value) {
  if (!value) return "Waiting for worker";
  const normalized = value.includes("T")
    ? value
    : value.replace(" ", "T") + "Z";
  const date = new Date(normalized);
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        timeZone: "Asia/Kolkata",
      });
}

async function api(path, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 25000);
  try {
    const headers = {
      ...(options.method
        ? { "Content-Type": "application/json", "X-CSRF-Token": state.csrf }
        : {}),
      ...options.headers,
    };
    const response = await fetch(path, {
      ...options,
      headers,
      signal: controller.signal,
      cache: "no-store",
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(
        typeof result.detail === "string"
          ? result.detail
          : "Could not complete that action.",
      );
    }
    return result;
  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error(
        "Could not confirm the action in time. Retry the same form to avoid duplicates.",
      );
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

function saveDraft() {
  try {
    sessionStorage.setItem(
      "bb-draft",
      JSON.stringify({
        id: submissionId,
        topic: $("topic").value,
        notes: $("notes").value,
        urls: $("urls").value,
        lastPayload: state.lastPayload,
      }),
    );
  } catch {
    /* Form works without browser storage. */
  }
}

try {
  const saved = JSON.parse(sessionStorage.getItem("bb-draft") || "null");
  if (saved && /^[a-f0-9]{32}$/.test(saved.id)) {
    submissionId = saved.id;
    $("topic").value = saved.topic || "";
    $("notes").value = saved.notes || "";
    $("urls").value = saved.urls || "";
    state.lastPayload = saved.lastPayload || null;
    if (saved.notes || saved.urls) $("advanced").open = true;
  }
} catch {
  /* Ignore stale draft. */
}

function navigate() {
  const page = ["create", "library", "system"].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "create";
  for (const item of document.querySelectorAll(".page")) {
    item.hidden = item.id !== `page-${page}`;
  }
  for (const item of document.querySelectorAll(".nav-link")) {
    const selected = item.dataset.page === page;
    item.classList.toggle("active", selected);
    if (selected) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
  const title = {
    create: "Create reels",
    library: "My reels",
    system: "System status",
  }[page];
  document.title = `${title} · Backbench Bytes`;
}

window.addEventListener("hashchange", navigate);
navigate();

document.querySelectorAll(".nav-link").forEach((node) =>
  node.addEventListener("click", () => {
    state.batchFilter = null;
    $("search").value = "";
    renderLibrary();
  }),
);

document.addEventListener("keydown", (event) => {
  if (
    event.key.toLowerCase() === "n" &&
    !event.metaKey &&
    !event.ctrlKey &&
    !event.altKey &&
    !event.shiftKey &&
    !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) &&
    !document.querySelector("dialog[open]")
  ) {
    event.preventDefault();
    location.hash = "create";
    requestAnimationFrame(() => {
      navigate();
      $("topic").focus();
    });
  }
});

$("topic-form").addEventListener("input", () => {
  $("form-error").hidden = true;
  saveDraft();
});

$("topic-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (state.submitting) return;
  if (!state.csrf) {
    toast("Still connecting to the local server. Try again shortly.", true);
    return;
  }
  const values = {
    topic: $("topic").value.trim(),
    notes: $("notes").value.trim(),
    urls: sourceList($("urls").value),
  };
  if (!values.topic) {
    $("form-error").textContent = "Enter a topic first.";
    $("form-error").hidden = false;
    $("topic").focus();
    return;
  }
  const signature = JSON.stringify(values);
  if (state.lastPayload && state.lastPayload !== signature) {
    submissionId = newId();
  }
  state.lastPayload = signature;
  saveDraft();
  state.submitting = true;
  $("generate").disabled = true;
  $("generate-label").textContent = "Saving…";
  $("form-error").hidden = true;
  try {
    const result = await api("/api/batches", {
      method: "POST",
      body: JSON.stringify({ submission_id: submissionId, ...values }),
    });
    const baseMsg = result.duplicate
      ? "This topic is already in your queue. No duplicate was created."
      : "Topic saved. Your four reels are in the queue.";
    const wakeNote =
      result.worker &&
      result.worker.started === false &&
      !state.snapshot?.worker?.running &&
      result.worker.message
        ? ` ${result.worker.message}`
        : "";
    toast(baseMsg + wakeNote);
    $("topic-form").reset();
    $("advanced").open = false;
    submissionId = newId();
    state.lastPayload = null;
    try {
      sessionStorage.removeItem("bb-draft");
    } catch {
      /* Optional storage. */
    }
    await refresh();
  } catch (error) {
    $("form-error").textContent = error.message;
    $("form-error").hidden = false;
    if (error.message.toLowerCase().includes("documentation")) {
      $("advanced").open = true;
      $("urls").focus();
    }
  } finally {
    state.submitting = false;
    $("generate").disabled = false;
    updateGenerateLabel();
  }
});

function updateGenerateLabel() {
  if (!state.submitting) {
    $("generate-label").textContent =
      state.snapshot?.usage.remaining === 0
        ? "Queue 4 reels"
        : "Create 4 reels";
  }
}

function renderBatches() {
  if (!state.snapshot) return;
  const sig = JSON.stringify({
    batches: state.snapshot.batches,
    remaining: state.snapshot.usage.remaining,
  });
  if (sig === state.batchSignature) return;
  state.batchSignature = sig;

  const container = $("batch-list");
  container.replaceChildren();
  const batches = state.snapshot.batches;
  $("batch-count").textContent = batches.length;
  if (!batches.length) {
    const empty = el("div", "empty-state compact");
    empty.append(
      el("h3", "", "No batches yet"),
      el("p", "", "Submit a topic above to queue your first four reels."),
    );
    container.append(empty);
    return;
  }

  for (const batch of batches) {
    const card = el("article", "batch-card");
    const main = el("div", "batch-main");
    main.append(el("h3", "", batch.topic));

    const totalExpected =
      batch.status === "Ready" && batch.reels.length
        ? batch.reels.length
        : Math.max(4, batch.reels.length);
    const localCount = batch.reels.filter((r) => r.available).length;
    const countText =
      localCount > batch.ready_count
        ? `${localCount} of ${totalExpected} ready to watch · ${batch.ready_count} saved to Drive`
        : `${batch.ready_count} of ${totalExpected} ready`;

    const sub = el("div", "batch-subtitle");
    const dateLabel = formatDate(batch.created_at);
    if (dateLabel) sub.append(el("span", "", dateLabel));
    if (batch.revision_of) sub.append(el("span", "", "Revised stories"));
    sub.append(el("span", "", countText));

    const current = batch.reels.find((r) => active.has(r.status));
    if (current) {
      sub.append(el("span", "", `${labels[current.status]}: ${current.title}`));
    } else if (["Queued", "RetryQueued"].includes(batch.status)) {
      sub.append(
        el(
          "span",
          "",
          state.snapshot.usage.remaining === 0
            ? "Waiting for tomorrow's limit"
            : "Waiting for worker",
        ),
      );
    } else if (batch.status === "LocalReady") {
      sub.append(
        el(
          "span",
          "",
          state.snapshot.usage.remaining === 0
            ? "Drive delivery waits for the next daily allowance"
            : "Waiting for Drive delivery",
        ),
      );
    }
    main.append(sub);
    if (batch.error && attention.has(batch.status)) {
      main.append(el("div", "batch-error", batch.error));
    }

    const meta = el("div", "batch-meta");
    meta.append(badge(batch.status));
    if (batch.status === "NeedsAuth") {
      const reconnect = el("button", "text-button", "Reconnect Google");
      reconnect.type = "button";
      reconnect.addEventListener("click", () =>
        document.querySelector("#page-system .reconnect").click(),
      );
      meta.append(reconnect);
    } else if (batch.can_retry) {
      const retry = el(
        "button",
        "text-button",
        batch.status === "NeedsSources"
          ? "Fix sources & retry"
          : batch.reels.length
            ? "Retry failed reels"
            : "Retry batch",
      );
      retry.type = "button";
      retry.addEventListener("click", () =>
        batch.status === "NeedsSources"
          ? openRetry(batch)
          : retryBatch(batch, {}, retry),
      );
      meta.append(retry);
      if (batch.can_edit_sources && batch.status !== "NeedsSources") {
        const edit = el("button", "text-button", "Edit input");
        edit.type = "button";
        edit.addEventListener("click", () => openRetry(batch));
        meta.append(edit);
      }
    } else if (batch.reels.length) {
      const view = el("button", "text-button", "View reels →");
      view.type = "button";
      view.addEventListener("click", () => {
        state.batchFilter = batch.id;
        $("search").value = "";
        $("reel-filter").value = "all";
        renderLibrary();
        location.hash = "library";
      });
      meta.append(view);
    }
    card.append(main, meta);
    container.append(card);
  }
}

function renderLibrary() {
  if (!state.snapshot) return;
  const query = $("search").value.toLowerCase().trim();
  const filter = $("reel-filter").value;

  const filterBar = $("batch-filter-bar");
  if (state.batchFilter) {
    const batch = state.snapshot.batches.find(
      (b) => b.id === state.batchFilter,
    );
    const matchReel = state.snapshot.reels.find(
      (r) => r.input_id === state.batchFilter,
    );
    const topicLabel =
      batch?.topic || matchReel?.batch_topic || "Selected batch";
    $("batch-filter-label").textContent = `Batch: ${topicLabel}`;
    filterBar.hidden = false;
  } else {
    filterBar.hidden = true;
  }

  const sig = JSON.stringify({
    reels: state.snapshot.reels,
    batchFilter: state.batchFilter,
    query,
    filter,
  });
  if (sig === state.librarySignature) return;
  state.librarySignature = sig;

  const reels = state.snapshot.reels.filter(
    (r) =>
      (!state.batchFilter || r.input_id === state.batchFilter) &&
      `${r.title} ${r.topic} ${r.batch_topic || ""}`
        .toLowerCase()
        .includes(query) &&
      (filter === "all" ||
        (filter === "ready" && r.available) ||
        (filter === "attention" && attention.has(r.status)) ||
        (filter === "working" && !r.available && !attention.has(r.status))),
  );
  $("library-count").textContent =
    `${reels.length} reel${reels.length === 1 ? "" : "s"}`;

  const container = $("reel-grid");
  container.replaceChildren();
  if (!reels.length) {
    const empty = el("div", "empty-state");
    empty.append(
      el(
        "h3",
        "",
        query ? "No reels match that search" : "No reels in this view",
      ),
      el(
        "p",
        "",
        state.batchFilter
          ? "Clear the batch filter or change the status filter."
          : "Create a batch or switch the status filter.",
      ),
    );
    container.append(empty);
    return;
  }

  for (const reel of reels) {
    const card = el("article", "reel-card");
    const preview = el(reel.available ? "button" : "div", "reel-thumbnail");
    if (reel.available) {
      preview.type = "button";
      preview.setAttribute("aria-label", `Preview ${reel.title}`);
      const image = el("img");
      image.src = fileUrl(reel, "thumbnail.png");
      image.alt = reel.title;
      image.loading = "lazy";
      image.addEventListener("error", () => {
        image.hidden = true;
      });
      const overlay = el("span", "play-overlay");
      const circle = el("span", "play-circle");
      circle.append(icon("play"));
      overlay.append(circle);
      preview.append(
        image,
        overlay,
        el(
          "span",
          "duration-tag",
          `${Math.round(reel.duration || 35)}s · 9:16`,
        ),
      );
      preview.addEventListener("click", () => openPreview(reel));
    } else {
      const placeholder = el("div", "working-placeholder");
      placeholder.append(
        icon(attention.has(reel.status) ? "activity" : "film"),
        el("span", "", labels[reel.status] || reel.status),
      );
      preview.append(placeholder);
    }

    const info = el("div", "reel-info");
    info.append(
      el("div", "reel-topic", reel.batch_topic || reel.topic),
      el("h3", "", reel.title),
    );
    if (reel.error && attention.has(reel.status)) {
      info.append(el("p", "reel-error", reel.error));
    }
    const footer = el("div", "reel-card-footer");
    footer.append(badge(reel.status));
    if (reel.available) {
      const download = el("a", "icon-button");
      download.href = fileUrl(reel, "final.mp4", true);
      download.setAttribute("download", "");
      download.setAttribute("aria-label", `Download ${reel.title}`);
      download.title = `Download ${reel.title}`;
      download.append(icon("download"));
      footer.append(download);
    }
    info.append(footer);
    card.append(preview, info);
    container.append(card);
  }
}

$("search").addEventListener("input", () => {
  state.batchFilter = null;
  renderLibrary();
});
$("reel-filter").addEventListener("change", renderLibrary);
$("clear-batch-filter").addEventListener("click", () => {
  state.batchFilter = null;
  renderLibrary();
});

async function detail(name) {
  if (!state.preview) return;
  const key = `${state.preview.id}/${name}`;
  state.detailKey = key;
  state.detailReady = false;
  $("copy-detail").disabled = true;

  document.querySelectorAll("[data-file]").forEach((button) => {
    const selected = button.dataset.file === name;
    button.setAttribute("aria-selected", selected ? "true" : "false");
    button.setAttribute("tabindex", selected ? "0" : "-1");
    if (selected) $("detail-text").setAttribute("aria-labelledby", button.id);
  });

  $("detail-text").textContent = "Loading…";
  try {
    const response = await fetch(fileUrl(state.preview, name));
    if (!response.ok) throw new Error();
    const text = await response.text();
    if (state.detailKey === key) {
      $("detail-text").textContent = text;
      state.detailReady = true;
      $("copy-detail").disabled = false;
    }
  } catch {
    if (state.detailKey === key) {
      $("detail-text").textContent =
        "Could not open this file. Try again shortly.";
    }
  }
}

function openPreview(reel) {
  state.preview = reel;
  $("preview-title").textContent = reel.title;
  $("preview-meta").textContent =
    `${Math.round(reel.duration || 35)}s · ${reel.status === "Ready" ? "Saved to Drive" : "Local export"}`;
  $("preview-download").href = fileUrl(reel, "final.mp4", true);
  setLink($("preview-drive"), reel.drive_url);
  $("player").src = fileUrl(reel, "final.mp4");
  $("preview-dialog").showModal();
  $("player")
    .play()
    .catch(() => {});
  detail("caption.txt");
}

$("close-preview").addEventListener("click", () => $("preview-dialog").close());
$("preview-dialog").addEventListener("close", () => {
  $("player").pause();
  $("player").removeAttribute("src");
  $("player").load();
  state.preview = null;
  state.detailKey = null;
  state.detailReady = false;
});
$("player").addEventListener("error", () => {
  if (state.preview) {
    toast(
      "Could not open this video. Refresh the page and check its batch status.",
      true,
    );
  }
});

for (const dialog of [$("preview-dialog"), $("retry-dialog")]) {
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", () => {
    if ($("toast").parentElement === dialog) document.body.append($("toast"));
  });
}

document
  .querySelectorAll("[data-file]")
  .forEach((button) =>
    button.addEventListener("click", () => detail(button.dataset.file)),
  );

document.querySelector(".detail-tabs").addEventListener("keydown", (event) => {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  const tabs = [...document.querySelectorAll("[data-file]")];
  const current = tabs.indexOf(document.activeElement);
  if (current < 0) return;
  event.preventDefault();
  const next =
    event.key === "Home"
      ? 0
      : event.key === "End"
        ? tabs.length - 1
        : (current + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) %
          tabs.length;
  tabs[next].focus();
  detail(tabs[next].dataset.file);
});

$("copy-detail").addEventListener("click", async () => {
  if (!state.detailReady) return;
  try {
    await navigator.clipboard.writeText($("detail-text").textContent);
    toast("Copied to clipboard.");
  } catch {
    toast("Select the text to copy it manually.", true);
  }
});

function openRetry(batch) {
  state.retry = batch;
  $("retry-title").textContent =
    batch.status === "NeedsSources"
      ? "Add sources & retry"
      : "Update input & retry";
  $("retry-notes").value = batch.notes || "";
  $("retry-urls").value = (batch.urls || []).join("\n");
  $("retry-urls").required = batch.status === "NeedsSources";
  $("retry-error").hidden = true;
  $("retry-dialog").showModal();
}

async function retryBatch(batch, changes = {}, button = null) {
  if (button) button.disabled = true;
  try {
    const result = await api(
      `/api/batches/${encodeURIComponent(batch.id)}/retry`,
      {
        method: "POST",
        body: JSON.stringify(changes),
      },
    );
    if ($("retry-dialog").open) $("retry-dialog").close();
    const wakeNote =
      result.worker &&
      result.worker.started === false &&
      !state.snapshot?.worker?.running &&
      result.worker.message
        ? ` ${result.worker.message}`
        : "";
    toast("Retry queued. Successful reels will be kept." + wakeNote);
    await refresh();
    return true;
  } catch (error) {
    if ($("retry-dialog").open) {
      $("retry-error").textContent = error.message;
      $("retry-error").hidden = false;
    } else {
      toast(error.message, true);
    }
    return false;
  } finally {
    if (button) button.disabled = false;
  }
}

$("retry-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.retry) return;
  const button = $("retry-form").querySelector("[type=submit]");
  await retryBatch(
    state.retry,
    {
      notes: $("retry-notes").value.trim(),
      urls: sourceList($("retry-urls").value),
    },
    button,
  );
});
$("close-retry").addEventListener("click", () => $("retry-dialog").close());

document.querySelectorAll(".check-queue").forEach((button) =>
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const result = await api("/api/worker/run", {
        method: "POST",
        body: "{}",
      });
      toast(result.message);
      await refresh();
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  }),
);

document.querySelectorAll(".reconnect").forEach((button) =>
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const result = await api("/api/google/reconnect", {
        method: "POST",
        body: "{}",
      });
      toast(
        result.message + " Complete the connection in the Google setup tab.",
      );
      await refresh();
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  }),
);

function render(data) {
  $("reel-count").textContent = data.reels.filter((r) => r.available).length;
  $("quota-note").textContent =
    data.usage.remaining === 0
      ? `Daily limit reached (${data.usage.completed} / ${data.usage.limit})`
      : `${data.usage.completed} / ${data.usage.limit} today`;

  if (
    Array.isArray(data.profile.registered_topics) &&
    data.profile.registered_topics.length
  ) {
    $("sources-help").textContent =
      `Required for topics beyond ${data.profile.registered_topics.join(", ")}. Up to 6 public HTTPS links, one per line.`;
  }

  $("profile-language").textContent = data.profile.language;
  $("profile-voice").textContent = data.profile.voice;
  $("profile-speed").textContent =
    data.profile.pacing || `${data.profile.speed}×`;
  $("profile-limit").textContent = `${data.usage.limit} reels / day`;

  const workerText = data.worker.running
    ? "Worker is busy"
    : data.worker.enabled
      ? "Worker ready"
      : "Worker not installed";
  const workerMode = data.worker.running
    ? "busy"
    : data.worker.enabled
      ? "good"
      : "bad";
  const chip = $("worker-chip");
  chip.replaceChildren(
    el("span", `dot ${workerMode}`),
    el("span", "", workerText),
  );
  $("worker-status").className = `status-badge ${workerMode}`;
  $("worker-status").textContent = workerText;

  $("system-dot").className =
    `dot ${data.google.error || !data.worker.enabled ? "bad" : "good"}`;
  $("google-status").className =
    `status-badge ${data.google.checking ? "" : data.google.connected ? "good" : "bad"}`;
  $("google-status").textContent = data.google.checking
    ? "Checking"
    : data.google.connected
      ? "Connected"
      : "Needs attention";

  $("google-banner").hidden = !data.google.error;
  $("google-banner-text").textContent = data.google.error || "";
  $("banner-setup-link").hidden = !data.worker.reconnecting;
  $("google-reconnecting").hidden = !data.worker.reconnecting;

  $("key-status").textContent =
    `${data.profile.enabled_keys} enabled key${data.profile.enabled_keys === 1 ? "" : "s"}`;
  $("key-status").className =
    `status-badge ${data.profile.enabled_keys ? "good" : "bad"}`;

  setLink($("top-drive"), data.links.drive);
  setLink($("system-drive"), data.links.drive);
  setLink($("sheet-link"), data.links.sheet);
  updateGenerateLabel();
  renderBatches();
  renderLibrary();
}

async function refresh() {
  if (state.refreshing) return;
  state.refreshing = true;
  try {
    const data = await api("/api/overview");
    state.csrf = data.csrf_token;
    state.snapshot = data;
    $("offline-banner").hidden = true;
    const signature = JSON.stringify(data);
    if (signature !== state.signature) {
      state.signature = signature;
      render(data);
    }
  } catch {
    $("offline-banner").hidden = false;
  } finally {
    state.refreshing = false;
  }
}

$("preview-dialog").setAttribute("aria-labelledby", "preview-title");
$("retry-dialog").setAttribute("aria-labelledby", "retry-title");
refresh();
setInterval(() => {
  if (!document.hidden) refresh();
}, 5000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});
