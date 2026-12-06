/** Shared application state, cross-module hook registry, and pure utility helpers. */

export const SVG_THEMES = ["dark", "light", "parchment", "print", "checker"];
export const STORAGE_KEY = "photon.clerk.tabs.v1";
export const RECENT_ACTIONS_KEY = "photon.clerk.recent_actions.v1";

function loadRecentActions() {
  try {
    const raw = localStorage.getItem(RECENT_ACTIONS_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((x) => typeof x === "string").slice(0, 8) : [];
  } catch {
    return [];
  }
}

export function recordRecentAction(actionId) {
  if (!actionId) return;
  const next = [actionId, ...(state.recentActions || []).filter((id) => id !== actionId)].slice(0, 8);
  state.recentActions = next;
  try {
    localStorage.setItem(RECENT_ACTIONS_KEY, JSON.stringify(next));
  } catch {
    // Ignore storage quota / sandbox restrictions
  }
}

export const state = {
  config: null,
  projectsDir: "",
  bookmarks: {},
  services: [],
  folioSessions: [],
  focusSlots: {},
  clipboard: { mode: "clear", paths: [] },
  tabs: [],
  closedTabs: [],
  activeTabId: null,
  nextTabSeq: 1,

  // View caches for active tab
  inspectData: null,
  sweepData: null,
  listData: null,
  previewData: null,
  mediaData: null,
  todosData: null,
  gitData: null,
  paletteActions: [],
  paletteGroups: [],
  paletteRecommendedIds: [],
  paletteGroup: "smart",
  paletteMnemonicMode: false,
  palettePrefill: null,
  paletteIndex: 0,
  recentActions: loadRecentActions(),
  openWithTarget: "",
  openWithOptions: [],
  openWithIndex: 0,
  openWithPaths: [],
  quickItems: [],
  quickIndex: 0,
  grepMatches: [],
  grepIndex: 0,
  grepQuery: "",

  // Global UI preferences
  svgTheme: "dark",
  facsimileOpacity: 0.45,
  showFacsimile: true,
  codeWrap: null,
  pendingChord: "",
  chordTimer: null,
  modalOpen: null,
  inputConfirmFn: null,
  activeStreamRunId: null,
  streamResolvers: new Map(),
};

// Constructable CSSStyleSheet cache for Shadow DOM SVG rendering
export const svgPreviewCache = new Map();

/** Late-bound cross-view callbacks registered by clerk.js bootstrap (avoids circular imports). */
export const hooks = {};

// ---- API Helpers ----
export async function apiGet(url) {
  const res = await fetch(url);
  if (!res.ok) {
    const txt = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${txt}`);
  }
  return res.json();
}

export async function apiPost(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const txt = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${txt}`);
  }
  return res.json();
}

export function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function fmtBytes(bytes) {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} K`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} M`;
  if (bytes < 1024 * 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} G`;
  return `${(bytes / (1024 * 1024 * 1024 * 1024)).toFixed(2)} T`;
}

export function fmtBytesZero(bytes) {
  return fmtBytes(bytes) || "0 B";
}

export function basename(p) {
  if (!p || p === "/") return "/";
  const parts = p.replace(/\/+$/, "").split("/");
  return parts[parts.length - 1] || "/";
}

export function parentPath(p) {
  if (!p || p === "/") return "/";
  const trimmed = p.replace(/\/+$/, "");
  const idx = trimmed.lastIndexOf("/");
  return idx <= 0 ? "/" : trimmed.slice(0, idx);
}

export function postNativeBridge(msg) {
  try {
    if (window.webkit?.messageHandlers?.photonApp) {
      window.webkit.messageHandlers.photonApp.postMessage(msg);
      return true;
    }
  } catch {
    // Running inside standard browser tab
  }
  return false;
}

export function toggleFullscreen() {
  if (postNativeBridge({ action: "fullscreen" })) {
    return;
  }
  if (document.fullscreenElement) {
    document.exitFullscreen?.().catch(() => {});
  } else {
    document.documentElement.requestFullscreen?.().catch(() => {});
  }
}

// ---- Toast & Console ----
export function showToast(message, { variant = "", actionLabel = "", onAction = null, ttl = 4200 } = {}) {
  const stack = document.getElementById("toast-stack");
  const el = document.createElement("div");
  el.className = `toast ${variant ? `is-${variant}` : ""}`;
  el.innerHTML = `<span>${esc(message)}</span>`;
  if (actionLabel && onAction) {
    const btn = document.createElement("button");
    btn.className = "pill-btn accent";
    btn.textContent = actionLabel;
    btn.addEventListener("click", () => {
      onAction();
      el.remove();
    });
    el.appendChild(btn);
  }
  stack.appendChild(el);
  setTimeout(() => el.remove(), ttl);
}

export function showConsoleOutput(result) {
  const drawer = document.getElementById("console-drawer");
  const dot = document.getElementById("console-status-dot");
  const title = document.getElementById("console-action-id");
  const meta = document.getElementById("console-meta");
  const out = document.getElementById("console-output");

  drawer.hidden = false;
  dot.className = `status-dot ${result.ok ? "ok" : "err"}`;
  title.textContent = result.action_id || "Command Output";
  const parts = [];
  if (result.dry_run) parts.push("DRY-RUN");
  if (typeof result.returncode === "number") parts.push(`exit=${result.returncode}`);
  if (result.duration_ms) parts.push(`${Math.round(result.duration_ms)} ms`);
  meta.textContent = parts.join(" · ");

  const lines = [];
  if (result.summary) lines.push(result.summary);
  if (result.command && result.command.length) lines.push(`$ ${result.command.join(" ")}`);
  if (result.stdout) lines.push(result.stdout);
  if (result.stderr) lines.push(`[stderr]\n${result.stderr}`);
  if (result.data && !result.stdout) {
    lines.push(JSON.stringify(result.data, null, 2));
  }
  out.textContent = lines.filter(Boolean).join("\n\n") || "(no output)";
  const stopBtn = document.getElementById("btn-console-stop");
  if (stopBtn) stopBtn.hidden = true;
}

export function startStreamingConsole(runId, actionId) {
  state.activeStreamRunId = runId;
  const drawer = document.getElementById("console-drawer");
  const dot = document.getElementById("console-status-dot");
  const title = document.getElementById("console-action-id");
  const meta = document.getElementById("console-meta");
  const out = document.getElementById("console-output");
  const stopBtn = document.getElementById("btn-console-stop");

  drawer.hidden = false;
  dot.className = "status-dot running";
  title.textContent = actionId || "Running Action";
  meta.textContent = "streaming…";
  out.textContent = "";
  if (stopBtn) {
    stopBtn.hidden = false;
    stopBtn.disabled = false;
  }
}

export function handleActionStreamEvent(ev) {
  if (!ev || !ev.run_id) return;
  const drawer = document.getElementById("console-drawer");
  const dot = document.getElementById("console-status-dot");
  const meta = document.getElementById("console-meta");
  const out = document.getElementById("console-output");
  const stopBtn = document.getElementById("btn-console-stop");

  if (ev.run_id === state.activeStreamRunId) {
    if (drawer) drawer.hidden = false;
    if (ev.chunk && out) {
      out.textContent += ev.chunk;
      out.scrollTop = out.scrollHeight;
    }
    if (ev.done) {
      state.activeStreamRunId = null;
      if (dot) dot.className = `status-dot ${ev.ok ? "ok" : "err"}`;
      const parts = [];
      if (ev.cancelled) parts.push("CANCELLED");
      if (typeof ev.returncode === "number") parts.push(`exit=${ev.returncode}`);
      if (ev.duration_ms) parts.push(`${Math.round(ev.duration_ms)} ms`);
      if (meta) meta.textContent = parts.join(" · ");
      if (stopBtn) stopBtn.hidden = true;
      showToast(ev.summary || `${ev.action_id}: ${ev.ok ? "ok" : "failed"}`, {
        variant: ev.ok ? "ok" : "err",
      });
      const statusEl = document.getElementById("status-info");
      if (statusEl) statusEl.textContent = `${ev.action_id} ${ev.ok ? "done" : "failed"}`;
    }
  }

  if (ev.done) {
    const resolver = state.streamResolvers.get(ev.run_id);
    if (resolver) {
      state.streamResolvers.delete(ev.run_id);
      resolver(ev);
    }
  }
}

export function playInAudioBar(rawUrl, title) {
  const bar = document.getElementById("audio-bar");
  const el = document.getElementById("audio-bar-el");
  const lbl = document.getElementById("audio-bar-title");
  if (!bar || !el) return;
  stopEmbeddedMedia(document);
  bar.hidden = false;
  if (lbl) lbl.textContent = title || basename(rawUrl);
  if (el.getAttribute("src") !== rawUrl) {
    el.setAttribute("src", rawUrl);
  }
  el.play().catch(() => {});
}

export function stopAudioBar() {
  const bar = document.getElementById("audio-bar");
  const el = document.getElementById("audio-bar-el");
  if (el) {
    try {
      el.pause();
      el.removeAttribute("src");
      el.load();
    } catch {
      // Ignore teardown errors
    }
  }
  if (bar) bar.hidden = true;
}

export async function apiDelete(url) {
  const res = await fetch(url, { method: "DELETE" });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`${res.status} ${txt.slice(0, 200)}`);
  }
  return res.json();
}

export function stopEmbeddedMedia(root = document) {
  if (!root) return;
  root.querySelectorAll("audio, video").forEach((el) => {
    if (el.id === "audio-bar-el") return;
    try {
      el.pause();
      el.removeAttribute("src");
      el.load();
    } catch {
      // Ignore media teardown errors
    }
  });
}


export function isPhotonApp() {
  return Boolean(window.webkit?.messageHandlers?.photonApp);
}


export async function copyTextToClipboard(text, label) {
  if (!text) return;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    showToast(`Copied ${label}: ${text}`, { variant: "ok", ttl: 2200 });
  } catch {
    showToast(`Copy failed (${text})`, { variant: "err" });
  }
}

export function spawnNewClerkWindow() {
  const curTab = state.tabs.find((t) => t.id === state.activeTabId);
  const targetPath = curTab?.path || state.projectsDir || "/";
  const curUrl = `${window.location.origin}/#path=${encodeURIComponent(targetPath)}`;
  if (!postNativeBridge({ action: "new_window", url: curUrl })) {
    window.open(curUrl, "_blank");
  }
}


export function clampIndex(idx, len) {
  if (len <= 0) return 0;
  return Math.max(0, Math.min(idx, len - 1));
}
