/**
 * PHOTON Clerk — Zero-Build Native ES6 Modular Cockpit Entry Point.
 *
 * Wires cross-module hooks, view dispatcher, SSE live sync, DOM listeners, and bootstrap.
 */

import {
  state,
  hooks,
  apiGet,
  basename,
  parentPath,
  postNativeBridge,
  toggleFullscreen,
  showToast,
  handleActionStreamEvent,
  stopAudioBar,
} from "./js/state.js";
import { cycleSvgTheme } from "./js/svg.js";
import {
  createTab,
  activeTab,
  saveTabs,
  loadSavedTabs,
  renderTabs,
  addNewTab,
  navigateTo,
  setMode,
  updateFocusPill,
  updateClipboardIndicator,
  getSelectedPathsForOp,
} from "./js/tabs.js";
import {
  openExternal,
  setClipboard,
  pasteClipboard,
  cancelActiveAction,
} from "./js/actions.js";
import {
  closeAllModals,
  promptRename,
  promptCreate,
  promptTrash,
  promptPinFocus,
  openPalette,
  renderPaletteList,
  openJumpModal,
  openQuickFinder,
  runQuickFinder,
  openGrepModal,
  runGrepSearch,
  openWithModal,
} from "./js/modals.js";
import { loadDashboardView } from "./js/views/dashboard.js";
import {
  loadMillerView,
  getFilteredMillerItems,
  renderMillerColumns,
  renderMillerPreview,
  setMillerSort,
  computeMillerDirSizes,
} from "./js/views/miller.js";
import {
  loadGalleryView,
  getFilteredGalleryItems,
  toggleGalleryView,
  openGalleryInSvxiv,
  renderGalleryStage,
  renderGalleryGrid,
} from "./js/views/gallery.js";
import { loadGitView } from "./js/views/git.js";
import { loadTodosView } from "./js/views/todos.js";
import { handleKeydown, moveSelection, applyLocalFilter } from "./js/keys.js";

// ---- Main View Dispatcher ----
async function loadCurrentView({ refresh = false } = {}) {
  const tab = activeTab();
  const views = ["dashboard", "files", "gallery", "git", "todos"];
  views.forEach((v) => {
    const id = v === "files" ? "miller-view" : `${v}-view`;
    document.getElementById(id).hidden = tab.mode !== v;
  });

  document.getElementById("status-info").textContent = "Loading...";
  try {
    if (tab.mode === "dashboard") {
      await loadDashboardView({ refresh });
    } else if (tab.mode === "files") {
      await loadMillerView();
    } else if (tab.mode === "gallery") {
      await loadGalleryView();
    } else if (tab.mode === "git") {
      await loadGitView();
    } else if (tab.mode === "todos") {
      await loadTodosView();
    }
    document.getElementById("status-info").textContent = `${tab.mode} · ready`;
  } catch (err) {
    document.getElementById("status-info").textContent = "Error";
    showToast(`Failed to load ${tab.mode}: ${err.message}`, { variant: "err" });
  }
}


// ---- Live Multi-Tab SSE ----
function connectSSE() {
  const dot = document.getElementById("sse-badge");
  const es = new EventSource("/api/events");
  es.addEventListener("connected", () => {
    dot.className = "sse-dot is-live";
    dot.title = "SSE Live Sync connected";
  });
  es.addEventListener("focus_updated", async (ev) => {
    try {
      const payload = JSON.parse(ev.data || "{}");
      if (payload.slots) {
        state.focusSlots = payload.slots;
      } else if (payload.entry) {
        state.focusSlots[payload.slot || "default"] = payload.entry;
      } else {
        const latest = await apiGet("/api/focus");
        state.focusSlots = latest.slots || {};
      }
      updateFocusPill();
      const entry = payload.entry || Object.values(state.focusSlots)[0];
      if (entry && entry.source !== "ui") {
        showToast(`AI/External Focus [${entry.slot}]: ${basename(entry.path)}${entry.note ? ` — ${entry.note}` : ""}`, {
          actionLabel: "Jump",
          onAction: () => navigateTo(entry.path, { mode: "files" }),
          ttl: 7000,
        });
      }
    } catch {
      // Ignore malformed SSE payload
    }
  });
  es.addEventListener("clipboard_updated", (ev) => {
    try {
      state.clipboard = JSON.parse(ev.data);
      updateClipboardIndicator();
      if (activeTab().mode === "files") renderMillerColumns();
    } catch {
      // Ignore
    }
  });
  es.addEventListener("fs_changed", () => {
    if (activeTab().mode === "files") loadMillerView();
  });
  es.addEventListener("folio_sessions_updated", (ev) => {
    try {
      const payload = JSON.parse(ev.data || "{}");
      state.folioSessions = payload.sessions || [];
      const lvl = state.inspectData?.context?.level;
      if (activeTab().mode === "dashboard" && (lvl === "workspace" || lvl === "repo")) {
        loadCurrentView();
      }
    } catch {
      // Ignore malformed SSE payload
    }
  });
  es.addEventListener("bookmarks_updated", (ev) => {
    try {
      const payload = JSON.parse(ev.data || "{}");
      if (payload.bookmarks) state.bookmarks = payload.bookmarks;
    } catch {
      // Ignore malformed SSE payload
    }
  });
  es.addEventListener("git_changed", () => {
    if (activeTab().mode === "git") loadGitView();
  });
  es.addEventListener("todos_changed", () => {
    if (activeTab().mode === "todos") loadTodosView();
  });
  es.addEventListener("action_stream", (ev) => {
    try {
      handleActionStreamEvent(JSON.parse(ev.data || "{}"));
    } catch {
      // Ignore malformed SSE payload
    }
  });
  es.onerror = () => {
    dot.className = "sse-dot is-err";
    dot.title = "SSE reconnecting...";
  };
}


// Register cross-module hooks cleanly before bootstrap
Object.assign(hooks, {
  activeTab,
  saveTabs,
  loadCurrentView,
  loadMillerView,
  getFilteredMillerItems,
  renderMillerColumns,
  renderMillerPreview,
  getFilteredGalleryItems,
  renderGalleryGrid,
  renderGalleryStage,
  moveSelection,
});

// ---- Wire DOM Listeners & Bootstrap ----
function bindListeners() {
  document.getElementById("btn-new-tab").addEventListener("click", () => addNewTab());
  document.getElementById("btn-up").addEventListener("click", () => {
    const tab = activeTab();
    navigateTo(parentPath(tab.path), { selectPath: tab.path });
  });
  document.getElementById("btn-new-window").addEventListener("click", () => {
    const curUrl = `${window.location.origin}/#path=${encodeURIComponent(activeTab().path)}`;
    if (!postNativeBridge({ action: "new_window", url: curUrl })) window.open(curUrl, "_blank");
  });
  document.getElementById("btn-fullscreen").addEventListener("click", toggleFullscreen);
  document.getElementById("btn-focus-pill").addEventListener("click", openJumpModal);
  document.getElementById("btn-quick-find").addEventListener("click", openQuickFinder);
  document.getElementById("btn-grep").addEventListener("click", openGrepModal);
  document.getElementById("btn-pin-focus").addEventListener("click", promptPinFocus);
  document.getElementById("btn-palette").addEventListener("click", () => openPalette());
  document.getElementById("btn-refresh").addEventListener("click", () => loadCurrentView({ refresh: true }));
  document.getElementById("btn-help").addEventListener("click", () => {
    state.modalOpen = "help";
    document.getElementById("help-modal").hidden = false;
  });

  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => setMode(btn.dataset.mode));
  });

  // Miller toolbar
  document.getElementById("btn-hidden").addEventListener("click", () => {
    activeTab().showHidden = !activeTab().showHidden;
    saveTabs();
    loadMillerView();
  });
  document.getElementById("btn-flatten").addEventListener("click", () => {
    activeTab().flatten = !activeTab().flatten;
    loadMillerView();
  });
  document.getElementById("miller-sort").addEventListener("change", (e) => {
    setMillerSort(e.target.value);
  });
  document.getElementById("btn-sort-rev").addEventListener("click", () => {
    setMillerSort(null, { toggleReverse: true });
  });
  document.getElementById("btn-dir-sizes").addEventListener("click", computeMillerDirSizes);
  document.getElementById("btn-mkdir").addEventListener("click", promptCreate);
  document.getElementById("btn-rename").addEventListener("click", promptRename);
  document.getElementById("btn-yank").addEventListener("click", () => setClipboard("copy"));
  document.getElementById("btn-cut").addEventListener("click", () => setClipboard("cut"));
  document.getElementById("btn-paste").addEventListener("click", pasteClipboard);
  document.getElementById("btn-trash").addEventListener("click", promptTrash);
  document.getElementById("btn-open-with").addEventListener("click", () => {
    const paths = getSelectedPathsForOp();
    openWithModal(paths[0] || activeTab().path, paths);
  });
  document.getElementById("btn-open-svxiv").addEventListener("click", () => {
    const paths = getSelectedPathsForOp();
    openExternal(paths[0] || activeTab().path, "svxiv", paths);
  });
  document.getElementById("btn-open-editor").addEventListener("click", () => {
    openExternal(getSelectedPathsForOp()[0] || activeTab().path, "editor");
  });
  document.getElementById("btn-open-term").addEventListener("click", () => {
    openExternal(activeTab().path, "terminal");
  });

  // Gallery toolbar
  document.getElementById("gallery-kind").addEventListener("change", (e) => {
    activeTab().galleryKind = e.target.value;
    saveTabs();
    loadGalleryView();
  });
  document.querySelectorAll("#gallery-presets .preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeTab().galleryPreset = btn.dataset.preset;
      saveTabs();
      loadGalleryView();
    });
  });
  let patTimer = null;
  document.getElementById("gallery-pattern").addEventListener("input", (e) => {
    activeTab().galleryPattern = e.target.value;
    clearTimeout(patTimer);
    patTimer = setTimeout(() => loadGalleryView(), 220);
  });
  document.getElementById("btn-gallery-toggle").addEventListener("click", toggleGalleryView);
  document.getElementById("btn-gallery-theme").addEventListener("click", cycleSvgTheme);
  document.getElementById("btn-gallery-svxiv").addEventListener("click", openGalleryInSvxiv);
  document.getElementById("btn-gallery-pin").addEventListener("click", promptPinFocus);

  // Filter bar
  document.getElementById("filter-input").addEventListener("input", (e) => {
    activeTab().filter = e.target.value;
    applyLocalFilter();
  });
  document.getElementById("btn-filter-clear").addEventListener("click", () => {
    activeTab().filter = "";
    document.getElementById("filter-input").value = "";
    document.getElementById("filter-bar").hidden = true;
    applyLocalFilter();
  });

  // Console, Audio Bar & Modals
  document.getElementById("btn-console-close").addEventListener("click", () => {
    document.getElementById("console-drawer").hidden = true;
  });
  document.getElementById("btn-console-stop")?.addEventListener("click", cancelActiveAction);
  document.getElementById("btn-audio-stop")?.addEventListener("click", stopAudioBar);
  document.getElementById("palette-input").addEventListener("input", () => {
    state.paletteIndex = 0;
    renderPaletteList();
  });
  let qfTimer = null;
  document.getElementById("quick-find-input").addEventListener("input", (e) => {
    clearTimeout(qfTimer);
    qfTimer = setTimeout(() => runQuickFinder(e.target.value), 120);
  });
  let grepTimer = null;
  document.getElementById("grep-input").addEventListener("input", () => {
    clearTimeout(grepTimer);
    grepTimer = setTimeout(() => runGrepSearch(), 180);
  });
  document.getElementById("grep-glob").addEventListener("input", () => {
    clearTimeout(grepTimer);
    grepTimer = setTimeout(() => runGrepSearch(), 220);
  });
  document.getElementById("input-modal-cancel").addEventListener("click", closeAllModals);
  document.getElementById("input-modal-ok").addEventListener("click", () => {
    const val = document.getElementById("input-modal-field").value;
    const fn = state.inputConfirmFn;
    closeAllModals();
    if (fn) fn(val);
  });
  document.querySelectorAll(".modal-close").forEach((b) => b.addEventListener("click", closeAllModals));
  document.querySelectorAll(".modal-backdrop").forEach((bd) => {
    bd.addEventListener("click", (e) => {
      if (e.target === bd) closeAllModals();
    });
  });

  window.addEventListener("keydown", handleKeydown);
  window.addEventListener("hashchange", applyUrlHash);
}

async function applyUrlHash() {
  const hash = window.location.hash || "";
  if (hash.startsWith("#path=")) {
    const target = decodeURIComponent(hash.slice(6));
    if (target) navigateTo(target);
  } else if (hash.startsWith("#focus=")) {
    const slot = decodeURIComponent(hash.slice(7));
    const data = await apiGet(`/api/focus?slot=${encodeURIComponent(slot)}`).catch(() => null);
    if (data && data.path) navigateTo(data.path, { mode: "files" });
  }
}

async function bootstrap() {
  bindListeners();
  const [cfgResp, focusResp, clipResp] = await Promise.all([
    apiGet("/api/config"),
    apiGet("/api/focus").catch(() => ({ slots: {} })),
    apiGet("/api/clipboard").catch(() => ({ mode: "clear", paths: [] })),
  ]);
  state.config = cfgResp.config;
  state.projectsDir = cfgResp.config.projects_dir;
  state.bookmarks = cfgResp.config.bookmarks || {};
  state.focusSlots = focusResp.slots || {};
  state.clipboard = clipResp;

  updateFocusPill();
  updateClipboardIndicator();

  if (!loadSavedTabs()) {
    const first = createTab(state.projectsDir, "dashboard");
    state.tabs = [first];
    state.activeTabId = first.id;
  }
  renderTabs();
  connectSSE();

  if (window.location.hash) {
    await applyUrlHash();
  } else {
    await loadCurrentView();
  }
}

bootstrap().catch((err) => {
  showToast(`Bootstrap failed: ${err.message}`, { variant: "err", ttl: 10000 });
});
