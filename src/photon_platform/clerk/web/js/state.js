/** Shared application state, cross-module hook registry, and pure utility helpers. */

export const SVG_THEMES = ["dark", "light", "parchment", "print", "checker"];
export const STORAGE_KEY = "photon.clerk.tabs.v1";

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
  paletteIndex: 0,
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
  const curUrl = `${window.location.origin}/#path=${encodeURIComponent(activeTab().path)}`;
  if (!postNativeBridge({ action: "new_window", url: curUrl })) {
    window.open(curUrl, "_blank");
  }
}


export function clampIndex(idx, len) {
  if (len <= 0) return 0;
  return Math.max(0, Math.min(idx, len - 1));
}
