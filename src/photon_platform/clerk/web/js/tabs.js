/** Multi-tab Ranger session state, history stack, chrome rendering, and selection marks. */

import {
  SVG_THEMES,
  STORAGE_KEY,
  state,
  hooks,
  esc,
  basename,
  postNativeBridge,
  stopEmbeddedMedia,
  showToast,
} from "./state.js";

// ---- Tab Management ----
export function createTab(path, mode = "dashboard") {
  const id = `tab-${state.nextTabSeq++}`;
  const initPath = path || state.projectsDir;
  return {
    id,
    path: initPath,
    mode,
    history: initPath ? [initPath] : [],
    historyIndex: 0,
    selectedIndex: 0,
    selectedPath: null,
    pendingJumpLine: null,
    marked: [],
    filter: "",
    showHidden: false,
    flatten: false,
    sortBy: "natural",
    sortReverse: false,
    dirSizes: {},
    orgPreset: "action_needed",
    orgSort: "health",
    orgCardView: false,
    galleryKind: "images",
    galleryPreset: "all",
    galleryPattern: "",
    galleryIndex: 0,
    galleryView: "grid",
    galleryZoom: 1,
  };
}

export function activeTab() {
  return state.tabs.find((t) => t.id === state.activeTabId) || state.tabs[0];
}

export function saveTabs() {
  try {
    const payload = {
      activeTabId: state.activeTabId,
      svgTheme: state.svgTheme,
      tabs: state.tabs.map((t) => ({
        id: t.id,
        path: t.path,
        mode: t.mode,
        orgPreset: t.orgPreset,
        orgSort: t.orgSort,
        orgCardView: t.orgCardView,
        showHidden: t.showHidden,
        sortBy: t.sortBy,
        sortReverse: t.sortReverse,
        galleryKind: t.galleryKind,
        galleryPreset: t.galleryPreset,
      })),
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  } catch {
    // Ignore storage quota errors
  }
}

export function loadSavedTabs() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return false;
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed.tabs) || parsed.tabs.length === 0) return false;
    if (parsed.svgTheme && SVG_THEMES.includes(parsed.svgTheme)) {
      state.svgTheme = parsed.svgTheme;
      document.body.dataset.svgTheme = state.svgTheme;
    }
    state.tabs = parsed.tabs.map((t) => ({
      ...createTab(t.path, t.mode || "dashboard"),
      ...t,
      marked: [],
      filter: "",
      flatten: false,
      selectedIndex: 0,
    }));
    state.activeTabId = parsed.activeTabId || state.tabs[0].id;
    return true;
  } catch {
    return false;
  }
}

export function renderTabs() {
  const list = document.getElementById("tabs-list");
  list.innerHTML = "";
  state.tabs.forEach((tab, idx) => {
    const el = document.createElement("div");
    el.className = `tab-item ${tab.id === state.activeTabId ? "is-active" : ""}`;
    el.setAttribute("role", "tab");
    el.title = `${tab.path} (${tab.mode})`;
    el.innerHTML = `
      <span class="tab-idx">${idx + 1}</span>
      <span class="tab-label">${esc(basename(tab.path))}</span>
      ${state.tabs.length > 1 ? '<button class="tab-close" title="Close tab (gc)">×</button>' : ""}
    `;
    el.addEventListener("click", (e) => {
      if (e.target.classList.contains("tab-close")) {
        closeTab(tab.id);
      } else {
        switchTab(tab.id);
      }
    });
    list.appendChild(el);
  });
}

export function addNewTab(path, mode = "dashboard") {
  const tab = createTab(path || activeTab()?.path || state.projectsDir, mode);
  state.tabs.push(tab);
  state.activeTabId = tab.id;
  saveTabs();
  renderTabs();
  hooks.loadCurrentView?.();
}


export function switchTab(id) {
  if (!state.tabs.some((t) => t.id === id)) return;
  stopEmbeddedMedia();
  state.activeTabId = id;
  saveTabs();
  renderTabs();
  hooks.loadCurrentView?.();
}

export function cycleTab(delta) {
  if (state.tabs.length < 2) return;
  const idx = state.tabs.findIndex((t) => t.id === state.activeTabId);
  const next = (idx + delta + state.tabs.length) % state.tabs.length;
  switchTab(state.tabs[next].id);
}

export function closeTab(id) {
  if (state.tabs.length <= 1) return;
  stopEmbeddedMedia();
  const idx = state.tabs.findIndex((t) => t.id === id);
  const closing = state.tabs[idx];
  if (closing) {
    state.closedTabs.push({ path: closing.path, mode: closing.mode });
    if (state.closedTabs.length > 20) state.closedTabs.shift();
  }
  state.tabs = state.tabs.filter((t) => t.id !== id);
  if (state.activeTabId === id) {
    state.activeTabId = state.tabs[Math.max(0, idx - 1)].id;
  }
  saveTabs();
  renderTabs();
  hooks.loadCurrentView?.();
}

export function restoreClosedTab() {
  const prev = state.closedTabs.pop();
  if (!prev) {
    showToast("No closed tabs to restore", { ttl: 1800 });
    return;
  }
  addNewTab(prev.path, prev.mode || "dashboard");
  showToast(`Restored tab: ${basename(prev.path)}`, { variant: "ok", ttl: 1800 });
}

// ---- Navigation & Breadcrumbs ----
export function navigateTo(
  path,
  { mode = null, selectPath = null, jumpLine = null, refresh = false, recordHistory = true } = {}
) {
  stopEmbeddedMedia();
  const tab = activeTab();
  const prevPath = tab.path;
  if (!Array.isArray(tab.history) || tab.history.length === 0) {
    tab.history = prevPath ? [prevPath] : [];
    tab.historyIndex = Math.max(0, tab.history.length - 1);
  }
  if (recordHistory && path && path !== prevPath) {
    tab.history = tab.history.slice(0, tab.historyIndex + 1);
    tab.history.push(path);
    if (tab.history.length > 40) tab.history.shift();
    tab.historyIndex = tab.history.length - 1;
  }
  tab.path = path;
  if (mode) tab.mode = mode;
  tab.selectedIndex = 0;
  tab.selectedPath = selectPath;
  tab.pendingJumpLine = jumpLine;
  tab.galleryIndex = 0;
  tab.galleryView = "grid";
  tab.galleryZoom = 1;
  tab.filter = "";
  document.getElementById("filter-bar").hidden = true;
  document.getElementById("filter-input").value = "";
  saveTabs();
  renderTabs();
  hooks.loadCurrentView?.({ refresh });
}

export function navigateHistory(delta) {
  const tab = activeTab();
  if (!Array.isArray(tab.history) || tab.history.length < 2) {
    showToast("No navigation history in this tab", { ttl: 1600 });
    return;
  }
  const next = tab.historyIndex + delta;
  if (next < 0 || next >= tab.history.length) {
    showToast(delta < 0 ? "At beginning of history" : "At end of history", { ttl: 1500 });
    return;
  }
  tab.historyIndex = next;
  navigateTo(tab.history[next], { recordHistory: false });
}

export function setMode(mode) {
  stopEmbeddedMedia();
  const tab = activeTab();
  tab.mode = mode;
  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.mode === mode);
  });
  saveTabs();
  hooks.loadCurrentView?.();
}

export function renderChrome(ctx) {
  const tab = activeTab();
  // Mode buttons
  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.mode === tab.mode);
  });
  // Context badge
  const badge = document.getElementById("ctx-badge");
  const level = ctx?.level || "filesystem";
  const arch = ctx?.archetype ? ` · ${ctx.archetype}` : "";
  badge.textContent = `${level}${arch}`;

  // Breadcrumbs
  const bc = document.getElementById("breadcrumbs");
  bc.innerHTML = "";
  const parts = tab.path.split("/").filter(Boolean);
  let acc = "";
  const rootBtn = document.createElement("button");
  rootBtn.className = "crumb";
  rootBtn.textContent = "/";
  rootBtn.addEventListener("click", () => navigateTo("/"));
  bc.appendChild(rootBtn);

  parts.forEach((seg, idx) => {
    acc += `/${seg}`;
    const target = acc;
    if (idx > 0) {
      const sep = document.createElement("span");
      sep.className = "crumb-sep";
      sep.textContent = "/";
      bc.appendChild(sep);
    }
    const btn = document.createElement("button");
    btn.className = "crumb";
    btn.textContent = seg;
    btn.addEventListener("click", () => navigateTo(target));
    bc.appendChild(btn);
  });

  // Status bar
  document.getElementById("status-path").textContent = tab.path;
  const markEl = document.getElementById("status-mark");
  if (tab.marked.length > 0) {
    markEl.hidden = false;
    markEl.textContent = `★ ${tab.marked.length} marked`;
  } else {
    markEl.hidden = true;
  }
  const filtEl = document.getElementById("status-filter");
  if (tab.filter) {
    filtEl.hidden = false;
    filtEl.textContent = `/${tab.filter}`;
  } else {
    filtEl.hidden = true;
  }

  const title = `Clerk — ${basename(tab.path)} (${tab.mode})`;
  document.title = title;
  postNativeBridge({ action: "title", title });
}

export function updateFocusPill() {
  const pill = document.getElementById("focus-pill-label");
  const slots = Object.values(state.focusSlots || {});
  if (slots.length === 0) {
    pill.textContent = "Focus: none";
    return;
  }
  const primary = state.focusSlots.default || slots[0];
  pill.textContent = `Focus[${primary.slot}]: ${basename(primary.path)}`;
}

export function updateClipboardIndicator() {
  const el = document.getElementById("clipboard-indicator");
  if (!el) return;
  if (state.clipboard.mode === "clear" || !state.clipboard.paths.length) {
    el.hidden = true;
    return;
  }
  el.hidden = false;
  el.textContent = `${state.clipboard.mode.toUpperCase()}: ${state.clipboard.paths.length} item(s)`;
}


// ---- Actions, Filesystem, Focus & External Launchers ----
export function toggleMark(path) {
  const tab = activeTab();
  const idx = tab.marked.indexOf(path);
  if (idx >= 0) tab.marked.splice(idx, 1);
  else tab.marked.push(path);
  renderChrome(state.inspectData?.context || state.listData?.context);
}

export function getSelectedPathsForOp() {
  const tab = activeTab();
  if (tab.marked.length > 0) return [...tab.marked];
  if (tab.mode === "files") {
    const items = (hooks.getFilteredMillerItems ? hooks.getFilteredMillerItems() : []);
    const cur = items[tab.selectedIndex];
    if (cur) return [cur.path];
  } else if (tab.mode === "gallery") {
    const items = (hooks.getFilteredGalleryItems ? hooks.getFilteredGalleryItems() : []);
    const cur = items[tab.galleryIndex];
    if (cur) return [cur.path];
  }
  return [tab.path];
}
