/**
 * PHOTON Clerk — Zero-Build Vanilla ES6 Ranger-in-the-Browser Cockpit.
 *
 * - Multi-tab Ranger sessions persisted in localStorage
 * - Adaptive Dashboard (Workspace / Org / Repo) + 3-Column Miller + Media Gallery + Git + Todos
 * - Shared svxiv Custom-CSS Shadow DOM + Constructable adoptedStyleSheets SVG rendering
 * - Eager-queued raster loading (zero detached lazy-load deadlocks, zero GPU blur)
 * - Live EventSource (/api/events) for Human-AI Focus handoff & cross-tab sync
 */

const SVG_THEMES = ["dark", "light", "parchment", "print", "checker"];
const STORAGE_KEY = "photon.clerk.tabs.v1";

const state = {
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
const sheetCache = new Map();
const svgPreviewCache = new Map();

async function getStyleSheet(channel) {
  if (sheetCache.has(channel)) return sheetCache.get(channel);
  const p = fetch(`/api/css/${channel}`)
    .then((r) => (r.ok ? r.text() : ""))
    .then((css) => {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(css);
      return sheet;
    })
    .catch(() => {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync("");
      return sheet;
    });
  sheetCache.set(channel, p);
  return p;
}

async function mountSvgIntoShadow(hostEl, preview) {
  const shadow = hostEl.shadowRoot || hostEl.attachShadow({ mode: "open" });
  const sheets = [
    await getStyleSheet("base"),
    await getStyleSheet(`theme/${state.svgTheme}`),
  ];
  if (preview.profile) {
    sheets.push(await getStyleSheet(`profile/${preview.profile}`));
  }
  if (preview.repo_css_id) {
    sheets.push(await getStyleSheet(`repo/${preview.repo_css_id}`));
  }
  shadow.adoptedStyleSheets = sheets;

  const isLight =
    state.svgTheme === "light" ||
    state.svgTheme === "parchment" ||
    state.svgTheme === "print";
  const cls = isLight ? "light-mode light-theme" : "dark-mode dark-theme";
  shadow.innerHTML = `<div class="svxiv-root ${cls}" style="width:100%;height:100%;display:flex;align-items:center;justify-content:center;">${preview.markup || ""}</div>`;
  const svg = shadow.querySelector("svg");
  if (svg) {
    svg.style.maxWidth = "100%";
    svg.style.maxHeight = "100%";
    svg.style.width = "100%";
    svg.style.height = "100%";
  }
}

// Concurrency-limited loader for Gallery tiles (prevents WebKit overload & detached img bugs)
const tileQueue = [];
let activeTileLoads = 0;
const MAX_TILE_CONCURRENCY = 8;

function resetTileQueue() {
  tileQueue.length = 0;
}

function enqueueTileLoad(fn) {
  tileQueue.push(fn);
  pumpTileQueue();
}

function pumpTileQueue() {
  while (activeTileLoads < MAX_TILE_CONCURRENCY && tileQueue.length > 0) {
    const task = tileQueue.shift();
    activeTileLoads += 1;
    Promise.resolve()
      .then(task)
      .catch(() => {})
      .finally(() => {
        activeTileLoads -= 1;
        pumpTileQueue();
      });
  }
}

// ---- API Helpers ----
async function apiGet(url) {
  const res = await fetch(url);
  if (!res.ok) {
    const txt = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status} ${txt}`);
  }
  return res.json();
}

async function apiPost(url, body) {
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

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmtBytes(bytes) {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} K`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} M`;
  if (bytes < 1024 * 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} G`;
  return `${(bytes / (1024 * 1024 * 1024 * 1024)).toFixed(2)} T`;
}

function fmtBytesZero(bytes) {
  return fmtBytes(bytes) || "0 B";
}

function basename(p) {
  if (!p || p === "/") return "/";
  const parts = p.replace(/\/+$/, "").split("/");
  return parts[parts.length - 1] || "/";
}

function parentPath(p) {
  if (!p || p === "/") return "/";
  const trimmed = p.replace(/\/+$/, "");
  const idx = trimmed.lastIndexOf("/");
  return idx <= 0 ? "/" : trimmed.slice(0, idx);
}

function postNativeBridge(msg) {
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

function toggleFullscreen() {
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
function showToast(message, { variant = "", actionLabel = "", onAction = null, ttl = 4200 } = {}) {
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

function showConsoleOutput(result) {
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

// ---- Tab Management ----
function createTab(path, mode = "dashboard") {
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
    marked: [],
    filter: "",
    showHidden: false,
    flatten: false,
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

function activeTab() {
  return state.tabs.find((t) => t.id === state.activeTabId) || state.tabs[0];
}

function saveTabs() {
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
        galleryKind: t.galleryKind,
        galleryPreset: t.galleryPreset,
      })),
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  } catch {
    // Ignore storage quota errors
  }
}

function loadSavedTabs() {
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

function renderTabs() {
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

function addNewTab(path, mode = "dashboard") {
  const tab = createTab(path || activeTab()?.path || state.projectsDir, mode);
  state.tabs.push(tab);
  state.activeTabId = tab.id;
  saveTabs();
  renderTabs();
  loadCurrentView();
}

function stopEmbeddedMedia(root = document) {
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

function switchTab(id) {
  if (!state.tabs.some((t) => t.id === id)) return;
  stopEmbeddedMedia();
  state.activeTabId = id;
  saveTabs();
  renderTabs();
  loadCurrentView();
}

function cycleTab(delta) {
  if (state.tabs.length < 2) return;
  const idx = state.tabs.findIndex((t) => t.id === state.activeTabId);
  const next = (idx + delta + state.tabs.length) % state.tabs.length;
  switchTab(state.tabs[next].id);
}

function closeTab(id) {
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
  loadCurrentView();
}

function restoreClosedTab() {
  const prev = state.closedTabs.pop();
  if (!prev) {
    showToast("No closed tabs to restore", { ttl: 1800 });
    return;
  }
  addNewTab(prev.path, prev.mode || "dashboard");
  showToast(`Restored tab: ${basename(prev.path)}`, { variant: "ok", ttl: 1800 });
}

// ---- Navigation & Breadcrumbs ----
function navigateTo(
  path,
  { mode = null, selectPath = null, refresh = false, recordHistory = true } = {}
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
  tab.galleryIndex = 0;
  tab.galleryView = "grid";
  tab.galleryZoom = 1;
  tab.filter = "";
  document.getElementById("filter-bar").hidden = true;
  document.getElementById("filter-input").value = "";
  saveTabs();
  renderTabs();
  loadCurrentView({ refresh });
}

function navigateHistory(delta) {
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

function setMode(mode) {
  stopEmbeddedMedia();
  const tab = activeTab();
  tab.mode = mode;
  document.querySelectorAll(".mode-btn").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.mode === mode);
  });
  saveTabs();
  loadCurrentView();
}

function renderChrome(ctx) {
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

function updateFocusPill() {
  const pill = document.getElementById("focus-pill-label");
  const slots = Object.values(state.focusSlots || {});
  if (slots.length === 0) {
    pill.textContent = "Focus: none";
    return;
  }
  const primary = state.focusSlots.default || slots[0];
  pill.textContent = `Focus[${primary.slot}]: ${basename(primary.path)}`;
}

function updateClipboardIndicator() {
  const el = document.getElementById("clipboard-indicator");
  if (!el) return;
  if (state.clipboard.mode === "clear" || !state.clipboard.paths.length) {
    el.hidden = true;
    return;
  }
  el.hidden = false;
  el.textContent = `${state.clipboard.mode.toUpperCase()}: ${state.clipboard.paths.length} item(s)`;
}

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

// ---- 1. Adaptive Dashboard View ----
async function loadDashboardView({ refresh = false } = {}) {
  const tab = activeTab();
  const url = `/api/inspect?path=${encodeURIComponent(tab.path)}&include_children=true&refresh=${refresh}`;
  const data = await apiGet(url);
  state.inspectData = data;
  renderChrome(data.context);

  const container = document.getElementById("dashboard-view");
  const level = data.context?.level || "filesystem";

  if (level === "workspace" && data.workspace) {
    const [svcResp, folioResp] = await Promise.all([
      apiGet("/api/services").catch(() => ({ services: [] })),
      apiGet("/api/folio/sessions").catch(() => ({ sessions: [] })),
    ]);
    state.services = svcResp.services || [];
    state.folioSessions = folioResp.sessions || [];
    renderWorkspaceDashboard(container, data);
  } else if (level === "org" && data.org) {
    renderOrgDashboard(container, data);
  } else if (level === "subtree" && data.context?.subtree === "src" && data.repo) {
    const tree = await apiGet(`/api/tree/src?path=${encodeURIComponent(tab.path)}`);
    renderSrcDashboard(container, data, tree);
  } else if (level === "subtree" && data.context?.subtree === "docsrc" && data.repo) {
    const tree = await apiGet(`/api/tree/docsrc?path=${encodeURIComponent(tab.path)}`);
    renderDocsrcDashboard(container, data, tree);
  } else if (data.repo) {
    renderRepoDashboard(container, data);
  } else {
    const sysData = await apiGet(
      `/api/system/dashboard?path=${encodeURIComponent(tab.path)}&refresh=${refresh}`
    );
    if (sysData.scope === "home" || sysData.scope === "root") {
      document.getElementById("ctx-badge").textContent = sysData.scope;
    }
    renderSystemDashboard(container, sysData, { refresh });
  }
}

let sizeScanSeq = 0;

function renderMeterBar(pct, severity = "ok") {
  const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
  return `<div class="meter-track"><div class="meter-fill ${esc(severity)}" style="width:${clamped}%"></div></div>`;
}

function renderSystemDashboard(container, sys, { refresh = false } = {}) {
  const scope = sys.scope || "filesystem";
  const disk = sys.disk || {};
  const vitals = sys.vitals || {};
  const mem = vitals.memory || {};
  const updates = sys.updates || {};
  const mounts = sys.mounts || [];
  const entries = sys.entries || {};
  const services = sys.services || [];
  const failedUnits = sys.failed_user_units || [];
  const quickPlaces = sys.quick_places || [];
  const homeInfo = sys.home || null;
  const toolchain = updates.toolchain || {};

  const titleText =
    scope === "root"
      ? `System Root (/) — ${vitals.hostname || "localhost"}`
      : scope === "home"
        ? `Home (~) — ${vitals.user || "user"}@${vitals.hostname || "localhost"}`
        : basename(sys.path);

  const subtitleText =
    scope === "root"
      ? `${vitals.os_name || "Linux"} · kernel ${vitals.kernel || ""} (${vitals.arch || ""}) · up ${vitals.uptime_human || "—"}`
      : scope === "home"
        ? `${sys.path} · ${vitals.os_name || "Linux"} · up ${vitals.uptime_human || "—"}`
        : `${sys.path} · mount ${disk.mountpoint || "/"} (${disk.fstype || "fs"}) · ${entries.dirs || 0} dirs, ${entries.files || 0} files`;

  const activeServicesCount = services.filter(
    (s) => s.status?.active_state === "active" || s.status?.port_open
  ).length;

  const aptCount = updates.apt_upgradable_count || 0;
  const secCount = updates.apt_security_count || 0;
  const aptStatusPill = vitals.reboot_required
    ? '<span class="pill danger">Reboot Required</span>'
    : !updates.apt_available
      ? '<span class="pill">Cache N/A</span>'
      : aptCount === 0
        ? '<span class="pill ok">Up to date</span>'
        : secCount > 0
          ? `<span class="pill danger">${secCount} security</span>`
          : `<span class="pill warn">${aptCount} pending</span>`;

  // KPI cards tailored by scope
  const kpiDisk = `
    <div class="kpi-card">
      <div class="card-top">
        <span class="kpi-label">Disk (${esc(disk.mountpoint || "/")})</span>
        <span class="pill ${esc(disk.severity || "ok")}">${disk.used_pct ?? 0}%</span>
      </div>
      <div class="kpi-value">${fmtBytesZero(disk.free_bytes)} free</div>
      ${renderMeterBar(disk.used_pct, disk.severity)}
      <div class="kpi-sub">${fmtBytesZero(disk.used_bytes)} / ${fmtBytesZero(disk.total_bytes)}${disk.fstype ? ` · ${esc(disk.fstype)}` : ""}</div>
    </div>`;

  const kpiMemOrEntries =
    scope === "filesystem"
      ? `
    <div class="kpi-card">
      <div class="kpi-label">Directory Entries</div>
      <div class="kpi-value">${entries.total ?? 0}</div>
      <div class="kpi-sub">${entries.dirs ?? 0} dirs · ${entries.files ?? 0} files · ${entries.hidden ?? 0} hidden</div>
    </div>`
      : `
    <div class="kpi-card">
      <div class="card-top">
        <span class="kpi-label">Memory &amp; Load</span>
        <span class="pill ${esc(mem.severity || "ok")}">${mem.used_pct ?? 0}%</span>
      </div>
      <div class="kpi-value">${fmtBytesZero(mem.used_bytes)}</div>
      ${renderMeterBar(mem.used_pct, mem.severity)}
      <div class="kpi-sub">${fmtBytesZero(mem.available_bytes)} avail / ${fmtBytesZero(mem.total_bytes)} · load ${(vitals.load_avg || [0])[0]} (${vitals.cpu_count || 1}c)</div>
    </div>`;

  const kpiUpdates = `
    <div class="kpi-card">
      <div class="card-top">
        <span class="kpi-label">System Updates</span>
        ${aptStatusPill}
      </div>
      <div class="kpi-value">${updates.apt_available ? `${aptCount} apt` : "Local N/A"}</div>
      <div class="kpi-sub">${updates.apt_last_updated_age ? `cache ${esc(updates.apt_last_updated_age)}` : "APT cache status"}${updates.flatpak_app_count != null ? ` · ${updates.flatpak_app_count} flatpaks` : ""}</div>
    </div>`;

  const kpiFourth =
    scope === "home" && homeInfo
      ? `
    <div class="kpi-card">
      <div class="card-top">
        <span class="kpi-label">Services &amp; Trash</span>
        ${failedUnits.length ? `<span class="pill danger">${failedUnits.length} failed</span>` : `<span class="pill ok">${activeServicesCount}/${services.length} live</span>`}
      </div>
      <div class="kpi-value">${homeInfo.trash?.item_count ?? 0} in Trash</div>
      <div class="kpi-sub">${fmtBytesZero(homeInfo.trash?.size_bytes || 0)} · ${toolchain.uv_tool_count ?? 0} uv tools</div>
    </div>`
      : scope === "root"
        ? `
    <div class="kpi-card">
      <div class="card-top">
        <span class="kpi-label">Services &amp; Units</span>
        ${failedUnits.length ? `<span class="pill danger">${failedUnits.length} failed</span>` : '<span class="pill ok">healthy</span>'}
      </div>
      <div class="kpi-value">${activeServicesCount}/${services.length} live</div>
      <div class="kpi-sub">Python ${esc(vitals.python_version || "")} · ${esc(toolchain.uv_version || "")}</div>
    </div>`
        : `
    <div class="kpi-card">
      <div class="kpi-label">System Load</div>
      <div class="kpi-value">${(vitals.load_avg || [0])[0]}</div>
      <div class="kpi-sub">${(vitals.load_avg || []).join(" / ")} · up ${esc(vitals.uptime_human || "—")}</div>
    </div>`;

  // Header action buttons
  const headerActions = [
    scope !== "home" && sys.home_path
      ? `<button class="pill-btn sys-nav" data-path="${esc(sys.home_path)}">Home (~)</button>`
      : "",
    sys.projects_dir && sys.path !== sys.projects_dir
      ? `<button class="pill-btn accent sys-nav" data-path="${esc(sys.projects_dir)}">PROJECTS Fleet</button>`
      : "",
    scope !== "root" ? `<button class="pill-btn sys-nav" data-path="/">Root (/)</button>` : "",
    scope === "filesystem" && parentPath(sys.path) !== sys.path
      ? `<button class="pill-btn sys-nav" data-path="${esc(parentPath(sys.path))}">Parent</button>`
      : "",
    `<button id="sys-open-files" class="pill-btn">Files (wf)</button>`,
    scope !== "root" ? `<button id="sys-open-gallery" class="pill-btn">Gallery (wi)</button>` : "",
    `<button id="sys-refresh-btn" class="pill-btn">Refresh</button>`,
  ]
    .filter(Boolean)
    .join("");

  // Updates & Maintenance card (Home & Root)
  const aptRows = (updates.apt_packages || [])
    .slice(0, 30)
    .map(
      (p) => `
      <tr>
        <td><strong>${esc(p.name)}</strong> ${p.security ? '<span class="pill danger">security</span>' : ""}</td>
        <td class="muted">${esc(p.current)}</td>
        <td>${esc(p.candidate)}</td>
      </tr>`
    )
    .join("");

  const updatesCardHtml = `
    <div class="cockpit-card">
      <div class="card-top">
        <span class="card-title">System Updates &amp; Maintenance</span>
        ${aptStatusPill}
      </div>
      ${
        vitals.reboot_required
          ? `<div class="sys-alert danger">System reboot required${vitals.reboot_pkgs?.length ? `: ${esc(vitals.reboot_pkgs.slice(0, 5).join(", "))}` : ""}</div>`
          : ""
      }
      <div class="kv-grid">
        <span class="k">APT Upgradable</span>
        <span class="v">${updates.apt_available ? `${aptCount} package(s)${secCount ? ` (${secCount} security)` : ""}` : "Unavailable in current environment"}</span>
        <span class="k">APT Cache Age</span>
        <span class="v">${esc(updates.apt_last_updated_age || "unknown")}</span>
        ${
          updates.flatpak_app_count != null
            ? `<span class="k">Flatpak Apps</span><span class="v">${updates.flatpak_app_count} installed</span>`
            : ""
        }
        ${
          failedUnits.length
            ? `<span class="k">Failed Units</span><span class="v" style="color:var(--ui-danger);">${esc(failedUnits.join(", "))}</span>`
            : ""
        }
      </div>
      <div class="toolbar-group">
        <code class="cmd-chip">${esc(updates.upgrade_command || "sudo apt update && sudo apt upgrade")}</code>
        <button id="sys-copy-upgrade" class="tool-btn">Copy</button>
      </div>
      ${
        aptRows
          ? `<div class="sys-pkg-scroll">
              <table class="repo-table compact-table">
                <thead><tr><th>Package</th><th>Current</th><th>Candidate</th></tr></thead>
                <tbody>${aptRows}</tbody>
              </table>
            </div>`
          : updates.apt_available
            ? '<div class="muted">No pending APT package upgrades in local cache.</div>'
            : ""
      }
    </div>`;

  // Second Cockpit card: Home Environment OR Root Host Vitals
  const envCardHtml =
    scope === "home" && homeInfo
      ? `
    <div class="cockpit-card">
      <div class="card-top">
        <span class="card-title">Home Environment &amp; Toolchain</span>
        <span class="pill accent">Python ${esc(toolchain.python_version || "")}</span>
      </div>
      <div class="kv-grid">
        <span class="k">uv Toolchain</span>
        <span class="v">${esc(toolchain.uv_version || "—")}</span>
        <span class="k">.photon Dotfiles</span>
        <span class="v">${
          homeInfo.dotfiles
            ? `<span class="pill ${homeInfo.dotfiles.is_dirty ? "danger" : "ok"}">${esc(homeInfo.dotfiles.branch)}${homeInfo.dotfiles.is_dirty ? ` · ${homeInfo.dotfiles.dirty_count} dirty` : " · clean"}</span> <button class="tool-btn sys-nav" data-path="${esc(homeInfo.dotfiles.path)}">Inspect</button>`
            : '<span class="muted">not found</span>'
        }</span>
        <span class="k">Desktop Trash</span>
        <span class="v">${homeInfo.trash?.item_count ?? 0} item(s) · ${fmtBytesZero(homeInfo.trash?.size_bytes || 0)}${
          homeInfo.trash?.exists
            ? ` <button class="tool-btn sys-open-path-files" data-path="${esc(homeInfo.trash.path)}">Open</button>`
            : ""
        }</span>
        <span class="k">Swap Usage</span>
        <span class="v">${fmtBytesZero(mem.swap_used_bytes || 0)} / ${fmtBytesZero(mem.swap_total_bytes || 0)} (${mem.swap_used_pct ?? 0}%)</span>
      </div>
      ${
        (toolchain.uv_tools || []).length
          ? `<div class="muted" style="margin-top:4px;">uv tools (${toolchain.uv_tools.length}):</div>
             <div class="pill-row">${toolchain.uv_tools.map((t) => `<span class="pill">${esc(t)}</span>`).join("")}</div>`
          : ""
      }
    </div>`
      : `
    <div class="cockpit-card">
      <div class="card-top">
        <span class="card-title">Host &amp; Kernel Vitals</span>
        <span class="pill accent">${esc(vitals.arch || "")}</span>
      </div>
      <div class="kv-grid">
        <span class="k">OS</span><span class="v">${esc(vitals.os_name || "—")}</span>
        <span class="k">Kernel</span><span class="v">${esc(vitals.kernel || "—")}</span>
        <span class="k">Hostname</span><span class="v">${esc(vitals.hostname || "—")}</span>
        <span class="k">Uptime</span><span class="v">${esc(vitals.uptime_human || "—")}</span>
        <span class="k">CPU / Load</span><span class="v">${vitals.cpu_count || 1} cores · ${(vitals.load_avg || []).join(" / ")} (${vitals.load_pct ?? 0}%)</span>
        <span class="k">RAM</span><span class="v">${fmtBytesZero(mem.used_bytes)} used · ${fmtBytesZero(mem.available_bytes)} avail / ${fmtBytesZero(mem.total_bytes)}</span>
        <span class="k">Swap</span><span class="v">${fmtBytesZero(mem.swap_used_bytes || 0)} / ${fmtBytesZero(mem.swap_total_bytes || 0)} (${mem.swap_used_pct ?? 0}%)</span>
        <span class="k">Toolchain</span><span class="v">Python ${esc(vitals.python_version || "")} · ${esc(toolchain.uv_version || "")}</span>
      </div>
    </div>`;

  // Mounted Filesystems table
  const mountRowsHtml = mounts
    .map(
      (m) => `
      <tr class="repo-row mount-row" data-path="${esc(m.mountpoint)}">
        <td>
          <div class="repo-cell-name">
            ${fileIcon({ is_dir: true, name: m.mountpoint })}
            <span>${esc(m.mountpoint)}</span>
            ${m.is_root ? '<span class="pill accent">root</span>' : ""}
            ${m.is_home && !m.is_root ? '<span class="pill info">home</span>' : ""}
          </div>
        </td>
        <td class="muted">${esc(m.device)}</td>
        <td><span class="pill">${esc(m.fstype)}</span></td>
        <td style="min-width:140px;">${renderMeterBar(m.used_pct, m.severity)}</td>
        <td><span class="pill ${esc(m.severity)}">${m.used_pct}%</span></td>
        <td>${fmtBytesZero(m.used_bytes)}</td>
        <td>${fmtBytesZero(m.free_bytes)}</td>
        <td class="muted">${fmtBytesZero(m.total_bytes)}</td>
      </tr>`
    )
    .join("");

  // Quick Places grid
  const placesHtml = quickPlaces
    .map(
      (p) => `
      <button type="button" class="place-card sys-nav" data-path="${esc(p.path)}">
        <div class="row-left">
          ${fileIcon(p)}
          <span class="place-label">${esc(p.label)}</span>
        </div>
        <span class="pill">${esc(p.tag)}</span>
      </button>`
    )
    .join("");

  // Managed Services compact strip (on Home & Root)
  const servicesStripHtml =
    services.length && (scope === "home" || scope === "root")
      ? `
      <div class="section-heading">
        <span>Managed Desktop-Web Apps (${activeServicesCount}/${services.length} live)</span>
        <span class="muted">systemd --user &amp; standalone windows</span>
      </div>
      <div class="card-grid">
        ${services
          .map((s) => {
            const st = s.status || {};
            const live = st.active_state === "active" || st.port_open;
            const iconPath = s.icon || st.icon_resolved;
            const iconImg =
              iconPath && iconPath.startsWith("/")
                ? `<img class="mini-medallion" src="/api/raw?path=${encodeURIComponent(iconPath)}" alt="" />`
                : "";
            return `
            <div class="service-card">
              <div class="card-top">
                <div class="repo-cell-name">${iconImg}<span class="card-title">${esc(s.title)}</span></div>
                <span class="pill ${live ? "ok" : ""}">${esc(live ? "active" : st.active_state || "inactive")}</span>
              </div>
              <div class="toolbar-group">
                <button class="tool-btn accent svc-launch" data-id="${esc(s.id)}">App Window</button>
                <a class="tool-btn" href="${esc(s.url)}" target="_blank" rel="noopener">Browser</a>
                <button class="tool-btn svc-verb" data-id="${esc(s.id)}" data-verb="restart">Restart</button>
              </div>
            </div>`;
          })
          .join("")}
      </div>`
      : "";

  container.innerHTML = `
    <div class="dash-header">
      <div class="dash-title-wrap">
        <div>
          <h1 class="dash-title">${esc(titleText)}</h1>
          <p class="dash-subtitle">${esc(subtitleText)}</p>
        </div>
      </div>
      <div class="toolbar-group">${headerActions}</div>
    </div>

    <div class="kpi-grid">
      ${kpiDisk}
      ${kpiMemOrEntries}
      ${scope !== "filesystem" ? kpiUpdates : ""}
      ${kpiFourth}
    </div>

    <div class="section-heading">
      <span>Disk Usage Breakdown — ${esc(sys.path)}</span>
      <div class="toolbar-group">
        <span id="sys-sizes-meta" class="muted">Scanning sizes...</span>
        <button id="sys-sizes-hidden" class="tool-btn is-on" title="Include hidden dotfiles (.cache, .local, etc.)">. Hidden</button>
        <button id="sys-sizes-rescan" class="tool-btn">Rescan Sizes</button>
      </div>
    </div>
    <div id="sys-storage-panel" class="storage-panel">
      <div class="storage-loading">Measuring folder sizes for ${esc(sys.path)}...</div>
    </div>

    ${
      scope !== "filesystem"
        ? `
      <div class="section-heading">
        <span>Situational Awareness</span>
        <span class="muted">Live host vitals, packages &amp; environment</span>
      </div>
      <div class="cockpit-grid">
        ${updatesCardHtml}
        ${envCardHtml}
      </div>`
        : ""
    }

    ${
      mounts.length && scope !== "filesystem"
        ? `
      <div class="section-heading">
        <span>Mounted Filesystems (${mounts.length})</span>
        <span class="muted">Click any mountpoint to inspect its storage</span>
      </div>
      <table class="repo-table">
        <thead>
          <tr><th>Mountpoint</th><th>Device</th><th>FS</th><th>Usage</th><th>%</th><th>Used</th><th>Free</th><th>Total</th></tr>
        </thead>
        <tbody>${mountRowsHtml}</tbody>
      </table>`
        : ""
    }

    ${
      placesHtml
        ? `
      <div class="section-heading">
        <span>Quick Places</span>
        <span class="muted">Click to open Dashboard · Middle-click for new tab</span>
      </div>
      <div class="places-grid">${placesHtml}</div>`
        : ""
    }

    ${servicesStripHtml}
  `;

  // Wire navigation & action buttons
  document.getElementById("sys-open-files")?.addEventListener("click", () => setMode("files"));
  document.getElementById("sys-open-gallery")?.addEventListener("click", () => setMode("gallery"));
  document.getElementById("sys-refresh-btn")?.addEventListener("click", () => loadCurrentView({ refresh: true }));
  document.getElementById("sys-copy-upgrade")?.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(updates.upgrade_command || "sudo apt update && sudo apt upgrade");
      showToast("Copied upgrade command", { variant: "ok", ttl: 1800 });
    } catch {
      showToast("Clipboard unavailable", { variant: "err" });
    }
  });

  container.querySelectorAll(".sys-nav, .mount-row").forEach((el) => {
    el.addEventListener("click", () => navigateTo(el.dataset.path, { mode: "dashboard" }));
    el.addEventListener("auxclick", (e) => {
      if (e.button === 1) {
        e.preventDefault();
        addNewTab(el.dataset.path, "dashboard");
      }
    });
  });

  container.querySelectorAll(".sys-open-path-files").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      navigateTo(el.dataset.path, { mode: "files" });
    });
  });

  container.querySelectorAll(".svc-launch").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await apiPost(`/api/services/${btn.dataset.id}/launch`, {});
      showToast(res.ok ? `Launched ${btn.dataset.id} window` : "Launch failed", {
        variant: res.ok ? "ok" : "err",
      });
    });
  });

  container.querySelectorAll(".svc-verb").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await apiPost(`/api/services/${btn.dataset.id}/${btn.dataset.verb}`, {});
      showConsoleOutput({ action_id: `service.${btn.dataset.id}.${btn.dataset.verb}`, ...res });
      loadCurrentView();
    });
  });

  // Async Stage 2: Load directory size breakdown
  let includeHidden = true;
  const hiddenBtn = document.getElementById("sys-sizes-hidden");
  const rescanBtn = document.getElementById("sys-sizes-rescan");

  async function fetchAndRenderSizes({ forceRefresh = false } = {}) {
    const seq = ++sizeScanSeq;
    const panel = document.getElementById("sys-storage-panel");
    const meta = document.getElementById("sys-sizes-meta");
    if (!panel) return;
    if (forceRefresh) {
      panel.innerHTML = `<div class="storage-loading">Recalculating sizes for ${esc(sys.path)}...</div>`;
    }
    try {
      const sdata = await apiGet(
        `/api/system/sizes?path=${encodeURIComponent(sys.path)}&include_hidden=${includeHidden}&refresh=${forceRefresh}`
      );
      if (seq !== sizeScanSeq) return;
      if (meta) {
        meta.textContent = `${fmtBytesZero(sdata.total_bytes)} across ${sdata.total_entries} items · ${sdata.elapsed_ms} ms${sdata.cached ? " (cached)" : ""}${sdata.partial ? " · partial permissions" : ""}`;
      }
      renderStorageBreakdown(panel, sdata);
    } catch (err) {
      if (seq !== sizeScanSeq) return;
      panel.innerHTML = `<div class="empty-box">Size scan failed: ${esc(err.message)}</div>`;
    }
  }

  hiddenBtn?.addEventListener("click", () => {
    includeHidden = !includeHidden;
    hiddenBtn.classList.toggle("is-on", includeHidden);
    fetchAndRenderSizes({ forceRefresh: false });
  });

  rescanBtn?.addEventListener("click", () => {
    fetchAndRenderSizes({ forceRefresh: true });
  });

  fetchAndRenderSizes({ forceRefresh: refresh });
}

function renderStorageBreakdown(panel, sdata) {
  const items = sdata.items || [];
  if (!items.length) {
    panel.innerHTML = '<div class="empty-box">No readable entries in this directory.</div>';
    return;
  }
  const maxBytes = Math.max(1, items[0]?.size_bytes || 1);

  panel.innerHTML = items
    .map((item) => {
      const barPct = Math.max(1.5, Math.round((item.size_bytes / maxBytes) * 100));
      const barCls =
        item.share_pct >= 35 ? "is-heavy" : item.share_pct >= 12 ? "is-med" : "is-light";
      return `
      <div class="storage-row" data-path="${esc(item.path)}" data-dir="${item.is_dir}">
        <div class="storage-name">
          ${fileIcon(item)}
          <span class="${fileNameClass(item)}">${esc(item.name)}</span>
          ${item.is_mount ? `<span class="pill info">${esc(item.mount_fstype || "mount")}</span>` : ""}
        </div>
        <div class="storage-bar-col">
          <div class="storage-bar-track">
            <div class="storage-bar-fill ${barCls}" style="width:${barPct}%"></div>
          </div>
        </div>
        <div class="storage-size">${fmtBytesZero(item.size_bytes)}</div>
        <div class="storage-pct muted">${item.share_pct.toFixed(1)}%</div>
        <button type="button" class="tool-btn storage-files-btn" data-path="${esc(item.path)}" data-dir="${item.is_dir}" title="Open in Miller Files">Files</button>
      </div>`;
    })
    .join("");

  panel.querySelectorAll(".storage-row").forEach((row) => {
    row.addEventListener("click", (e) => {
      if (e.target.closest(".storage-files-btn")) return;
      const target = row.dataset.path;
      if (row.dataset.dir === "true") {
        navigateTo(target, { mode: "dashboard" });
      } else {
        navigateTo(parentPath(target), { mode: "files", selectPath: target });
      }
    });
    row.addEventListener("auxclick", (e) => {
      if (e.button === 1 && row.dataset.dir === "true") {
        e.preventDefault();
        addNewTab(row.dataset.path, "dashboard");
      }
    });
  });

  panel.querySelectorAll(".storage-files-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const target = btn.dataset.path;
      if (btn.dataset.dir === "true") {
        navigateTo(target, { mode: "files" });
      } else {
        navigateTo(parentPath(target), { mode: "files", selectPath: target });
      }
    });
  });
}

function renderWorkspaceDashboard(container, data) {
  const ws = data.workspace;
  const repos = data.repos || [];
  const attentionRepos = repos.filter((r) => r.needs_attention);

  const orgCardsHtml = (ws.orgs || [])
    .map(
      (o) => `
      <div class="org-card" data-path="${esc(o.path)}">
        <div class="card-top">
          <span class="card-title">${esc(o.org)}</span>
          <span class="pill accent">${o.repo_count} repos</span>
        </div>
        <div class="pill-row">
          ${o.dirty_count ? `<span class="pill danger">${o.dirty_count} dirty</span>` : '<span class="pill ok">clean</span>'}
          ${o.non_main_count ? `<span class="pill warn">${o.non_main_count} branch</span>` : ""}
          ${o.ahead_count ? `<span class="pill info">↑${o.ahead_count} ahead</span>` : ""}
          ${o.missing_docs_count ? `<span class="pill warn">${o.missing_docs_count} no-docs</span>` : ""}
          ${o.stale_docs_count ? `<span class="pill warn">${o.stale_docs_count} stale-docs</span>` : ""}
          ${o.todo_count ? `<span class="pill">${o.todo_count} todos</span>` : ""}
        </div>
        <div class="pill-row">
          ${Object.entries(o.archetype_counts || {})
            .slice(0, 5)
            .map(([k, v]) => `<span class="pill">${esc(k)}: ${v}</span>`)
            .join("")}
        </div>
      </div>`
    )
    .join("");

  const attentionRowsHtml = attentionRepos
    .slice(0, 40)
    .map(
      (r) => `
      <tr class="repo-row" data-path="${esc(r.path)}">
        <td>
          <div class="repo-cell-name">
            ${r.medallion_path ? `<img class="mini-medallion" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="" />` : ""}
            <span>${esc(r.org)}/${esc(r.name)}</span>
          </div>
        </td>
        <td><span class="pill">${esc(r.archetype)}</span></td>
        <td>${esc(r.branch || "—")}</td>
        <td>
          <div class="pill-row">
            ${(r.health_flags || []).map((f) => `<span class="pill ${f.startsWith("dirty") ? "danger" : "warn"}">${esc(f)}</span>`).join("")}
          </div>
        </td>
        <td class="muted">${esc(r.last_commit_subject || "")}</td>
      </tr>`
    )
    .join("");

  const servicesHtml = (state.services || [])
    .map((s) => {
      const st = s.status || {};
      const live = st.active_state === "active" || st.port_open;
      const iconPath = s.icon || st.icon_resolved;
      const iconImg =
        iconPath && iconPath.startsWith("/")
          ? `<img class="mini-medallion" src="/api/raw?path=${encodeURIComponent(iconPath)}" alt="" />`
          : "";
      const stateLabel = st.port_open
        ? st.active_state === "active"
          ? "active"
          : "live"
        : !st.command_ok
          ? "venv err"
          : st.active_state || "inactive";
      const stateCls = live ? "ok" : !st.command_ok ? "danger" : "";
      return `
        <div class="service-card">
          <div class="card-top">
            <div class="repo-cell-name">${iconImg}<span class="card-title">${esc(s.title)}</span></div>
            <span class="pill ${stateCls}">${esc(stateLabel)}</span>
          </div>
          <div class="muted">${esc(s.id)} · <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.url)}</a></div>
          <div class="toolbar-group">
            <button class="tool-btn accent svc-launch" data-id="${esc(s.id)}" title="Open in standalone Alt-Tab window">App Window</button>
            <a class="tool-btn" href="${esc(s.url)}" target="_blank" rel="noopener">Browser</a>
            <button class="tool-btn svc-verb" data-id="${esc(s.id)}" data-verb="start">Start</button>
            <button class="tool-btn svc-verb" data-id="${esc(s.id)}" data-verb="restart">Restart</button>
            <button class="tool-btn svc-verb" data-id="${esc(s.id)}" data-verb="stop">Stop</button>
            <button class="tool-btn svc-logs" data-id="${esc(s.id)}">Logs</button>
          </div>
        </div>`;
    })
    .join("");

  const folioSessionsHtml = (state.folioSessions || [])
    .map(
      (f) => `
      <div class="service-card">
        <div class="card-top">
          <div class="repo-cell-name"><span class="card-title">${esc(f.org)} / ${esc(f.name)}</span></div>
          <span class="pill ok">:${esc(f.port)} live</span>
        </div>
        <div class="muted">Folio Review · PID ${esc(f.pid)} · <a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.url)}</a></div>
        <div class="toolbar-group">
          <button class="tool-btn accent folio-sess-open" data-path="${esc(f.repo_root)}" data-target="app">App Window</button>
          <a class="tool-btn" href="${esc(f.url)}" target="_blank" rel="noopener">Browser</a>
          <button class="tool-btn folio-sess-nav" data-path="${esc(f.repo_root)}">Repo</button>
          <button class="tool-btn danger folio-sess-stop" data-port="${esc(f.port)}">Stop</button>
        </div>
      </div>`
    )
    .join("");

  container.innerHTML = `
    <div class="dash-header">
      <div class="dash-title-wrap">
        <div>
          <h1 class="dash-title">PHOTON Workspace Fleet</h1>
          <p class="dash-subtitle">${esc(data.context.path)} · ${ws.elapsed_ms} ms (${ws.cache_hits} cached, ${ws.cache_misses} scanned)</p>
        </div>
      </div>
      <div class="toolbar-group">
        <button id="ws-refresh-btn" class="pill-btn">Force Rescan</button>
        <button id="ws-files-btn" class="pill-btn">Browse Files (wf)</button>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">Repositories</div>
        <div class="kpi-value">${ws.total_repos}</div>
        <div class="kpi-sub">across ${(ws.orgs || []).length} orgs</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Git Attention</div>
        <div class="kpi-value">${ws.dirty_count} dirty</div>
        <div class="kpi-sub">${ws.non_main_count} non-main · ${ws.ahead_count} unpushed</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Documentation</div>
        <div class="kpi-value">${ws.stale_docs_count} stale</div>
        <div class="kpi-sub">${ws.missing_docs_count} missing docs/</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Open Todos</div>
        <div class="kpi-value">${ws.total_todos}</div>
        <div class="kpi-sub">${attentionRepos.length} repos flagged</div>
      </div>
    </div>

    <div class="section-heading">
      <span>Organizations (${(ws.orgs || []).length})</span>
      <span class="muted">Click org to drill in · Middle-click for new tab</span>
    </div>
    <div class="card-grid">${orgCardsHtml}</div>

    <div class="section-heading">
      <span>Managed Desktop-Web Apps (${state.services.length})</span>
      <span class="muted">systemd --user &amp; standalone photon-app windows</span>
    </div>
    <div class="card-grid">${servicesHtml || '<div class="muted">No services configured in services.toml</div>'}</div>

    ${
      folioSessionsHtml
        ? `
      <div class="section-heading">
        <span>Active Folio Viewers (${state.folioSessions.length})</span>
        <span class="muted">On-demand publish folio review servers</span>
      </div>
      <div class="card-grid">${folioSessionsHtml}</div>`
        : ""
    }

    ${
      attentionRepos.length
        ? `
      <div class="section-heading">
        <span>Attention Radar (${attentionRepos.length})</span>
        <span class="muted">Dirty, non-main, unpushed, or stale/missing docs</span>
      </div>
      <table class="repo-table">
        <thead>
          <tr><th>Repository</th><th>Archetype</th><th>Branch</th><th>Flags</th><th>Latest Commit</th></tr>
        </thead>
        <tbody>${attentionRowsHtml}</tbody>
      </table>`
        : ""
    }
  `;

  document.getElementById("ws-refresh-btn")?.addEventListener("click", () => loadCurrentView({ refresh: true }));
  document.getElementById("ws-files-btn")?.addEventListener("click", () => setMode("files"));

  container.querySelectorAll(".org-card, .repo-row").forEach((el) => {
    el.addEventListener("click", () => navigateTo(el.dataset.path, { mode: "dashboard" }));
    el.addEventListener("auxclick", (e) => {
      if (e.button === 1) {
        e.preventDefault();
        addNewTab(el.dataset.path, "dashboard");
      }
    });
  });

  container.querySelectorAll(".svc-launch").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await apiPost(`/api/services/${btn.dataset.id}/launch`, {});
      showToast(res.ok ? `Launched ${btn.dataset.id} window` : "Launch failed", {
        variant: res.ok ? "ok" : "err",
      });
    });
  });

  container.querySelectorAll(".svc-verb").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await apiPost(`/api/services/${btn.dataset.id}/${btn.dataset.verb}`, {});
      showConsoleOutput({ action_id: `service.${btn.dataset.id}.${btn.dataset.verb}`, ...res });
      loadCurrentView();
    });
  });

  container.querySelectorAll(".svc-logs").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await apiGet(`/api/services/${btn.dataset.id}/logs?lines=80`);
      showConsoleOutput({ action_id: `service.${btn.dataset.id}.logs`, ok: res.ok, stdout: res.logs, stderr: res.stderr });
    });
  });

  container.querySelectorAll(".folio-sess-open").forEach((btn) => {
    btn.addEventListener("click", () => launchRepoFolio(btn.dataset.path, { target: btn.dataset.target || "app" }));
  });
  container.querySelectorAll(".folio-sess-nav").forEach((btn) => {
    btn.addEventListener("click", () => navigateTo(btn.dataset.path, { mode: "dashboard" }));
  });
  container.querySelectorAll(".folio-sess-stop").forEach((btn) => {
    btn.addEventListener("click", () => stopRepoFolio({ port: Number(btn.dataset.port) }));
  });
}

function filterOrgRepos(repos, tab) {
  let out = [...repos];
  if (tab.orgPreset === "action_needed") {
    out = out.filter((r) => r.needs_attention);
    if (out.length === 0) out = [...repos];
  } else if (tab.orgPreset === "dirty") {
    out = out.filter((r) => r.is_dirty || r.ahead > 0);
  } else if (tab.orgPreset === "non_main") {
    out = out.filter((r) => r.branch && r.branch !== "main" && r.branch !== "master");
  } else if (tab.orgPreset === "docs") {
    out = out.filter((r) => r.docs_status === "missing" || r.docs_status === "stale");
  } else if (tab.orgPreset === "codex") {
    out = out.filter((r) => r.archetype === "codex" || (r.capabilities || []).includes("book_codex"));
  }
  if (tab.filter) {
    const q = tab.filter.toLowerCase();
    out = out.filter(
      (r) =>
        r.name.toLowerCase().includes(q) ||
        (r.archetype || "").toLowerCase().includes(q) ||
        (r.description || "").toLowerCase().includes(q) ||
        (r.press_series || "").toLowerCase().includes(q)
    );
  }
  if (tab.orgSort === "name") out.sort((a, b) => a.name.localeCompare(b.name));
  else if (tab.orgSort === "recent") out.sort((a, b) => (b.last_commit_ts || 0) - (a.last_commit_ts || 0));
  else if (tab.orgSort === "dirty") out.sort((a, b) => (b.dirty_count || 0) - (a.dirty_count || 0));
  else if (tab.orgSort === "archetype") out.sort((a, b) => a.archetype.localeCompare(b.archetype) || a.name.localeCompare(b.name));
  else out.sort((a, b) => (b.health_flags?.length || 0) - (a.health_flags?.length || 0) || a.name.localeCompare(b.name));
  return out;
}

function renderOrgDashboard(container, data) {
  const tab = activeTab();
  const org = data.org;
  const allRepos = data.repos || [];
  const filtered = filterOrgRepos(allRepos, tab);
  tab.selectedIndex = Math.min(tab.selectedIndex, Math.max(0, filtered.length - 1));

  const presets = [
    ["action_needed", "1 Attention"],
    ["dirty", "2 Dirty/Ahead"],
    ["non_main", "3 Non-Main"],
    ["docs", "4 Docs"],
    ["codex", "5 Codex"],
    ["all", "6 All"],
  ];

  const bodyHtml = tab.orgCardView
    ? `<div class="card-grid">${filtered
        .map(
          (r) => `
          <div class="repo-card" data-path="${esc(r.path)}">
            <div class="card-top">
              <div class="repo-cell-name">
                ${r.medallion_path ? `<img class="mini-medallion" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="" />` : ""}
                <span>${esc(r.name)}</span>
              </div>
              <span class="pill">${esc(r.archetype)}</span>
            </div>
            <div class="muted">${esc(r.description || r.last_commit_subject || "")}</div>
            <div class="pill-row">
              ${r.branch ? `<span class="pill ${r.branch !== "main" ? "warn" : ""}">${esc(r.branch)}</span>` : ""}
              ${r.is_dirty ? `<span class="pill danger">${r.dirty_count} dirty</span>` : ""}
              ${r.docs_status !== "none" ? `<span class="pill ${r.docs_status === "fresh" ? "ok" : "warn"}">docs:${esc(r.docs_status)}</span>` : ""}
              ${r.press_series ? `<span class="pill accent">${esc(r.press_series)}</span>` : ""}
            </div>
          </div>`
        )
        .join("")}</div>`
    : `<table class="repo-table">
        <thead>
          <tr><th>Repository</th><th>Archetype</th><th>Branch</th><th>Docs</th><th>Flags / Press</th><th>Latest Commit</th></tr>
        </thead>
        <tbody>
          ${filtered
            .map(
              (r, idx) => `
            <tr class="repo-row ${idx === tab.selectedIndex ? "is-selected" : ""}" data-path="${esc(r.path)}" data-idx="${idx}">
              <td>
                <div class="repo-cell-name">
                  ${r.medallion_path ? `<img class="mini-medallion" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="" />` : ""}
                  <span>${esc(r.name)}</span>
                  ${r.version ? `<span class="muted">v${esc(r.version)}</span>` : ""}
                </div>
              </td>
              <td><span class="pill">${esc(r.archetype)}</span></td>
              <td>${esc(r.branch || "—")} ${r.ahead ? `<span class="pill info">↑${r.ahead}</span>` : ""}</td>
              <td><span class="pill ${r.docs_status === "fresh" ? "ok" : r.docs_status === "none" ? "" : "warn"}">${esc(r.docs_status)}</span></td>
              <td>
                <div class="pill-row">
                  ${(r.health_flags || []).map((f) => `<span class="pill ${f.startsWith("dirty") ? "danger" : "warn"}">${esc(f)}</span>`).join("")}
                  ${r.press_series ? `<span class="pill accent">${esc(r.press_series)}</span>` : ""}
                </div>
              </td>
              <td class="muted">${esc(r.last_commit_subject || "")}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;

  container.innerHTML = `
    <div class="dash-header">
      <div class="dash-title-wrap">
        <div>
          <h1 class="dash-title">${esc(org.org)}</h1>
          <p class="dash-subtitle">${org.repo_count} repos · ${org.dirty_count} dirty · ${org.non_main_count} non-main · ${org.missing_docs_count} missing docs · ${org.stale_docs_count} stale docs</p>
        </div>
      </div>
      <div class="toolbar-group">
        <button id="org-toggle-cards" class="pill-btn">${tab.orgCardView ? "Table View" : "Card View"}</button>
        <button id="org-files-btn" class="pill-btn">Files (wf)</button>
      </div>
    </div>

    <div class="slice-bar">
      <div class="preset-pills">
        ${presets
          .map(
            ([k, label]) =>
              `<button class="preset-btn org-preset ${tab.orgPreset === k ? "is-active" : ""}" data-preset="${k}">${label}</button>`
          )
          .join("")}
      </div>
      <div class="toolbar-group">
        <span class="muted">Showing ${filtered.length} / ${allRepos.length}</span>
        <select id="org-sort-select">
          <option value="health" ${tab.orgSort === "health" ? "selected" : ""}>Sort: Health</option>
          <option value="recent" ${tab.orgSort === "recent" ? "selected" : ""}>Sort: Recent</option>
          <option value="name" ${tab.orgSort === "name" ? "selected" : ""}>Sort: Name</option>
          <option value="dirty" ${tab.orgSort === "dirty" ? "selected" : ""}>Sort: Dirty</option>
          <option value="archetype" ${tab.orgSort === "archetype" ? "selected" : ""}>Sort: Archetype</option>
        </select>
      </div>
    </div>
    ${bodyHtml || '<div class="empty-box">No repositories match this filter.</div>'}
  `;

  container.querySelectorAll(".org-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      tab.orgPreset = btn.dataset.preset;
      tab.selectedIndex = 0;
      saveTabs();
      renderOrgDashboard(container, data);
    });
  });
  document.getElementById("org-sort-select")?.addEventListener("change", (e) => {
    tab.orgSort = e.target.value;
    saveTabs();
    renderOrgDashboard(container, data);
  });
  document.getElementById("org-toggle-cards")?.addEventListener("click", () => {
    tab.orgCardView = !tab.orgCardView;
    saveTabs();
    renderOrgDashboard(container, data);
  });
  document.getElementById("org-files-btn")?.addEventListener("click", () => setMode("files"));

  container.querySelectorAll(".repo-row, .repo-card").forEach((el) => {
    el.addEventListener("click", () => navigateTo(el.dataset.path, { mode: "dashboard" }));
    el.addEventListener("auxclick", (e) => {
      if (e.button === 1) {
        e.preventDefault();
        addNewTab(el.dataset.path, "dashboard");
      }
    });
  });

  container.querySelector(".repo-row.is-selected, .repo-card.is-selected")?.scrollIntoView({
    block: "nearest",
  });
}

function renderRepoDashboard(container, data) {
  const r = data.repo;
  const actions = data.available_actions || [];
  const subtrees = data.subtrees || [];
  const siteInfo = data.site || {};
  const hasSite = Boolean(siteInfo.available && siteInfo.url);
  const caps = r.capabilities || [];
  const hasFolio = caps.includes("folio_scans") || caps.includes("folio_review");
  const hasSphinx = caps.includes("sphinx_docs");
  const folioSess = data.folio_session || null;
  const reviewStr = Object.entries(r.folio_review_stats || {})
    .map(([k, v]) => `${k}:${v}`)
    .join(", ");

  const subtreesHtml = subtrees.length
    ? `
    <div class="subtree-strip">
      ${subtrees
        .map((st) => {
          const fakeEntry =
            st.kind === "python"
              ? { name: "x.py", file_kind: "python" }
              : st.kind === "rst"
                ? { name: "index.rst", file_kind: r.archetype === "codex" ? "rst_codex" : "rst_doc" }
                : st.kind === "shell"
                  ? { name: "x.sh" }
                  : st.kind === "html"
                    ? { name: "index.html" }
                    : st.kind === "image"
                      ? { name: "x.png" }
                      : st.kind === "studio"
                        ? { name: "x.scr", file_kind: "studio_script" }
                        : { is_dir: true, name: st.name };
          const isPrimary = st.name === "src" || st.name === "docsrc";
          let badgeHtml = `<span class="pill ${isPrimary ? "accent" : ""}">${st.mode === "dashboard" ? "Explore" : st.mode}</span>`;
          if (st.name === "docs" && hasSite) {
            badgeHtml = `<span class="pill ok subtree-action" data-launch="site" title="Open built website (Shift+Click for browser)">Site ↗</span>`;
          } else if (st.name === "resources" && hasFolio) {
            badgeHtml = `<span class="pill info subtree-action" data-launch="folio" title="Open Folio Review viewer (Shift+Click for browser)">${folioSess ? `:${esc(folioSess.port)} ↗` : "Folio ↗"}</span>`;
          }
          return `
          <button type="button" class="subtree-card ${isPrimary ? "is-primary" : ""}" data-path="${esc(st.path)}" data-mode="${esc(st.mode)}">
            <div class="row-left">
              ${fileIcon(fakeEntry)}
              <div class="subtree-card-text">
                <div class="subtree-card-title">${esc(st.name)}/</div>
                <div class="subtree-card-detail muted">${esc(st.detail || st.label)}</div>
              </div>
            </div>
            ${badgeHtml}
          </button>`;
        })
        .join("")}
    </div>`
    : "";

  container.innerHTML = `
    <div class="dash-header">
      <div class="dash-title-wrap">
        ${r.medallion_path ? `<img class="dash-medallion" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="medallion" />` : ""}
        <div>
          <h1 class="dash-title">${esc(r.org)} / ${esc(r.name)} ${r.version ? `<span class="pill accent">v${esc(r.version)}</span>` : ""}</h1>
          <p class="dash-subtitle">${esc(r.description || r.path)}</p>
          <div class="pill-row" style="margin-top:6px;">
            <span class="pill accent">${esc(r.archetype)}</span>
            ${caps.map((c) => `<span class="pill info">${esc(c)}</span>`).join("")}
            ${r.press_series ? `<span class="pill ok">Press: ${esc(r.press_series)} (${esc(r.press_stage || "")})</span>` : ""}
          </div>
        </div>
      </div>
      <div class="toolbar-group">
        ${hasSite ? `<button class="pill-btn ok" id="repo-site-btn" title="Open built website served by clerkd (Shift+Click for browser)">Website ↗</button>` : ""}
        ${hasFolio ? `<button class="pill-btn info" id="repo-folio-btn" title="Launch or focus Folio Review viewer (Shift+Click for browser)">${folioSess ? `Folio :${esc(folioSess.port)}` : "Folio Viewer"}</button>` : ""}
        <button class="pill-btn accent" id="repo-files-btn">Files (wf)</button>
        <button class="pill-btn" id="repo-gallery-btn">Gallery (wi)</button>
        <button class="pill-btn" id="repo-git-btn">Git (wg)</button>
        <button class="pill-btn" id="repo-svxiv-btn">svxiv</button>
        <button class="pill-btn" id="repo-term-btn">Terminal</button>
      </div>
    </div>

    ${subtreesHtml}

    <div class="cockpit-grid">
      <div class="cockpit-card">
        <div class="card-top">
          <span class="card-title">Git State</span>
          <span class="pill ${r.is_dirty ? "danger" : "ok"}">${r.is_dirty ? `${r.dirty_count} dirty` : "clean"}</span>
        </div>
        <div class="kv-grid">
          <span class="k">Branch</span><span class="v">${esc(r.branch || "no-git")}</span>
          <span class="k">Changes</span><span class="v">staged ${r.staged_count} · unstaged ${r.unstaged_count} · untracked ${r.untracked_count}</span>
          <span class="k">Sync</span><span class="v">ahead ${r.ahead} · behind ${r.behind} · stash ${r.stash_count}</span>
          <span class="k">Latest Tag</span><span class="v">${esc(r.latest_tag || "—")}</span>
          <span class="k">Last Commit</span><span class="v">${esc(r.last_commit_subject || "—")}</span>
        </div>
      </div>

      <div class="cockpit-card">
        <div class="card-top">
          <span class="card-title">Docs &amp; Codex</span>
          <span class="pill ${r.docs_status === "fresh" ? "ok" : r.docs_status === "none" ? "" : "warn"}">${esc(r.docs_status)}</span>
        </div>
        <div class="kv-grid">
          <span class="k">Docsrc</span><span class="v">${r.docsrc_rst_count} RST · ${r.svg_count} SVG</span>
          <span class="k">Code / Tests</span><span class="v">${r.py_file_count} .py · ${r.test_file_count} tests</span>
          <span class="k">Folios</span><span class="v">${r.folio_png_count} PNG · ${r.folio_rst_count} RST · ${r.pdf_count} PDF</span>
          <span class="k">Apparatus</span><span class="v">${r.has_apparatus ? "yes" : "no"}${reviewStr ? ` (${esc(reviewStr)})` : ""}</span>
          <span class="k">Books</span><span class="v">${(r.book_subtrees || []).map((b) => esc(b.title)).join(", ") || "—"}</span>
        </div>
        ${
          hasSite || hasSphinx || hasFolio
            ? `
          <div class="card-launch-row">
            ${hasSite ? `<button class="tool-btn ok" id="card-site-app" title="Open built website in a standalone photon-app window">Site Window</button><button class="tool-btn" id="card-site-browser" title="Open built website in browser">Browser ↗</button>` : ""}
            ${hasSphinx && !hasSite ? `<button class="tool-btn accent" id="card-build-docs">Build Docs</button>` : ""}
            ${hasFolio ? `<button class="tool-btn info" id="card-folio-app" title="Open Folio Review in a standalone photon-app window">${folioSess ? `Folio Window (:${esc(folioSess.port)})` : "Folio Window"}</button><button class="tool-btn" id="card-folio-browser" title="Open Folio Review in browser">Folio Tab ↗</button>` : ""}
            ${folioSess ? `<button class="tool-btn danger" id="card-folio-stop" title="Stop running Folio Review server on port ${esc(folioSess.port)}">Stop :${esc(folioSess.port)}</button>` : ""}
          </div>`
            : ""
        }
      </div>

      <div class="cockpit-card">
        <div class="card-top">
          <span class="card-title">Studio, Todos &amp; AI Routing</span>
          <span class="pill">${r.todo_count} todos</span>
        </div>
        <div class="kv-grid">
          <span class="k">Latest Log</span><span class="v">${esc(r.latest_log_date || "—")}</span>
          <span class="k">Studio Videos</span><span class="v">${r.video_package_count} packages · ${r.youtube_published_count} published</span>
          <span class="k">Skills</span><span class="v">${(r.governing_skills || []).join(", ") || "—"}</span>
          <span class="k">MCP Servers</span><span class="v">${(r.companion_mcp_servers || []).join(", ") || "—"}</span>
          <span class="k">Health Flags</span><span class="v">${(r.health_flags || []).join(", ") || "none"}</span>
        </div>
      </div>
    </div>

    <div class="section-heading">
      <span>Context Actions (${actions.length})</span>
      <span class="muted">Click to execute · Ctrl+P for params &amp; dry-run</span>
    </div>
    <div class="action-chips">
      ${actions
        .map(
          (a) =>
            `<button class="action-chip" data-action="${esc(a.id)}" title="${esc(a.description)}">
              <span>${esc(a.title)}</span>
              <span class="cat">${esc(a.category)}</span>
            </button>`
        )
        .join("")}
    </div>
  `;

  document.getElementById("repo-site-btn")?.addEventListener("click", (e) => {
    const target = e.shiftKey ? (isPhotonApp() ? "browser" : "app") : null;
    launchRepoSite(r.path, { target, relUrl: siteInfo.url });
  });
  document.getElementById("repo-folio-btn")?.addEventListener("click", (e) => {
    const target = e.shiftKey ? (isPhotonApp() ? "browser" : "app") : null;
    launchRepoFolio(r.path, { target });
  });
  document.getElementById("card-site-app")?.addEventListener("click", () =>
    launchRepoSite(r.path, { target: "app", relUrl: siteInfo.url })
  );
  document.getElementById("card-site-browser")?.addEventListener("click", () =>
    launchRepoSite(r.path, { target: isPhotonApp() ? "browser" : "tab", relUrl: siteInfo.url })
  );
  document.getElementById("card-build-docs")?.addEventListener("click", async () => {
    await runRegisteredAction("publish.build", {}, false);
    loadCurrentView({ refresh: true });
  });
  document.getElementById("card-folio-app")?.addEventListener("click", () =>
    launchRepoFolio(r.path, { target: "app" })
  );
  document.getElementById("card-folio-browser")?.addEventListener("click", () =>
    launchRepoFolio(r.path, { target: isPhotonApp() ? "browser" : "tab" })
  );
  document.getElementById("card-folio-stop")?.addEventListener("click", () =>
    stopRepoFolio({ path: r.path })
  );

  document.getElementById("repo-files-btn")?.addEventListener("click", () => setMode("files"));
  document.getElementById("repo-gallery-btn")?.addEventListener("click", () => setMode("gallery"));
  document.getElementById("repo-git-btn")?.addEventListener("click", () => setMode("git"));
  document.getElementById("repo-svxiv-btn")?.addEventListener("click", () => openExternal(r.path, "svxiv"));
  document.getElementById("repo-term-btn")?.addEventListener("click", () => openExternal(r.path, "terminal"));

  container.querySelectorAll(".action-chip").forEach((btn) => {
    btn.addEventListener("click", () => runRegisteredAction(btn.dataset.action, {}, false));
  });

  container.querySelectorAll(".subtree-action").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.stopPropagation();
      const target = e.shiftKey ? (isPhotonApp() ? "browser" : "app") : null;
      if (el.dataset.launch === "site") {
        launchRepoSite(r.path, { target, relUrl: siteInfo.url });
      } else if (el.dataset.launch === "folio") {
        launchRepoFolio(r.path, { target });
      }
    });
  });

  container.querySelectorAll(".subtree-card").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      if (e.target.closest(".subtree-action")) return;
      navigateTo(btn.dataset.path, { mode: btn.dataset.mode || "dashboard" });
    });
    btn.addEventListener("auxclick", (e) => {
      if (e.button === 1) {
        e.preventDefault();
        addNewTab(btn.dataset.path, btn.dataset.mode || "dashboard");
      }
    });
  });
}

// ---- Dedicated src/ Source Architecture Explorer ----
let splitPreviewSeq = 0;

async function loadSplitPreview(pane, path, { jumpLine = null, bannerHtml = "", onAfterRender = null } = {}) {
  const seq = ++splitPreviewSeq;
  pane.innerHTML = '<div class="empty-box">Loading preview...</div>';
  try {
    const pdata = await apiGet(`/api/preview?path=${encodeURIComponent(path)}`);
    if (seq !== splitPreviewSeq) return;
    await renderMillerPreview(pane, pdata);
    if (bannerHtml) {
      const body = pane.querySelector(".preview-body");
      if (body) {
        const wrap = document.createElement("div");
        wrap.className = "explorer-meta-banner";
        wrap.innerHTML = bannerHtml;
        body.prepend(wrap);
      }
    }
    // Add quick "Open in Files" button inside preview header
    const hdrTools = pane.querySelector(".preview-header .toolbar-group");
    if (hdrTools && !hdrTools.querySelector(".split-open-files")) {
      const fbtn = document.createElement("button");
      fbtn.className = "tool-btn split-open-files";
      fbtn.textContent = "Files";
      fbtn.title = "Reveal in 3-column Miller Files";
      fbtn.addEventListener("click", () =>
        navigateTo(parentPath(path), { mode: "files", selectPath: path })
      );
      hdrTools.prepend(fbtn);
    }
    if (jumpLine) {
      const lineEl = pane.querySelector(`.code-line[data-line="${jumpLine}"]`);
      if (lineEl) {
        lineEl.scrollIntoView({ behavior: "smooth", block: "center" });
        lineEl.classList.add("is-flash");
      }
    }
    if (onAfterRender) onAfterRender(pane, pdata);
  } catch (err) {
    if (seq !== splitPreviewSeq) return;
    pane.innerHTML = `<div class="empty-box">Preview failed: ${esc(err.message)}</div>`;
  }
}

function renderSrcDashboard(container, data, tree) {
  const r = data.repo;
  const subtrees = data.subtrees || [];
  const docsrcEntry = subtrees.find((s) => s.name === "docsrc");
  const t = tree.totals || {};
  let activeSubtab = "modules";
  let filterText = "";
  let showPrivate = false;
  let selectedPath = tree.default_file || null;

  const moduleByPath = new Map();
  (tree.packages || []).forEach((pkg) => {
    (pkg.modules || []).forEach((m) => moduleByPath.set(m.path, m));
  });

  const scriptsHtml = (tree.scripts || []).length
    ? `<div class="pill-row" style="margin-top:6px;">
        <span class="muted" style="font-size:11px;">CLI scripts:</span>
        ${tree.scripts
          .map(
            (sc) =>
              `<button type="button" class="pill accent src-script-chip" data-target="${esc(sc.target)}" title="${esc(sc.target)}">${esc(sc.name)}</button>`
          )
          .join("")}
      </div>`
    : "";

  container.innerHTML = `
    <div class="explorer-shell">
      <div class="explorer-top">
        <div class="dash-header" style="margin-bottom:8px;">
          <div class="dash-title-wrap">
            ${r.medallion_path ? `<img class="dash-medallion" style="width:40px;height:40px;" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="" />` : ""}
            <div>
              <h1 class="dash-title" style="font-size:16px;">
                ${esc(r.name)} / <span style="color:#6bb8f5;">${esc(tree.package_dotted || "src")}</span>
                ${tree.unwrapped ? '<span class="pill info" title="Auto-unwrapped namespace package folders">unwrapped</span>' : ""}
              </h1>
              <div class="pill-row" style="margin-top:4px;">
                <span class="pill">${t.packages || 0} pkgs</span>
                <span class="pill info">${t.modules || 0} modules</span>
                <span class="pill">${(t.lines || 0).toLocaleString()} lines</span>
                <span class="pill accent">${t.classes || 0} classes · ${t.functions || 0} funcs</span>
                <span class="pill ok">${t.tests || 0} tests</span>
                <span class="muted" style="font-size:11px;">${tree.elapsed_ms} ms</span>
              </div>
              ${scriptsHtml}
            </div>
          </div>
          <div class="toolbar-group">
            <button id="src-back-repo" class="pill-btn">Repo Cockpit</button>
            ${docsrcEntry ? `<button id="src-jump-docsrc" class="pill-btn accent">docsrc/</button>` : ""}
            ${tree.tests_dir ? `<button id="src-jump-tests" class="pill-btn">tests/</button>` : ""}
            <button id="src-open-files" class="pill-btn">Files (wf)</button>
          </div>
        </div>
      </div>

      <div class="split-explorer">
        <div class="explorer-nav">
          <div class="explorer-nav-bar">
            <div class="preset-pills">
              <button class="preset-btn src-tab is-active" data-tab="modules">Modules (${t.modules || 0})</button>
              <button class="preset-btn src-tab" data-tab="symbols">Symbols (${(tree.symbols || []).length})</button>
              ${t.tests ? `<button class="preset-btn src-tab" data-tab="tests">Tests (${t.tests})</button>` : ""}
            </div>
            <div class="explorer-filter-row">
              <input id="src-filter" class="explorer-search" type="text" placeholder="Filter modules, classes, functions..." />
              <button id="src-priv-toggle" class="tool-btn" hidden title="Show _private symbols">_priv</button>
            </div>
          </div>
          <div id="src-nav-list" class="explorer-nav-list"></div>
        </div>
        <div id="src-preview-pane" class="miller-preview explorer-preview">
          <div class="empty-box">Select a module or symbol to inspect source</div>
        </div>
      </div>
    </div>
  `;

  const listEl = document.getElementById("src-nav-list");
  const previewPane = document.getElementById("src-preview-pane");
  const privBtn = document.getElementById("src-priv-toggle");

  function openModulePreview(modPath, { jumpLine = null } = {}) {
    selectedPath = modPath;
    listEl.querySelectorAll(".nav-item").forEach((el) => {
      el.classList.toggle("is-selected", el.dataset.path === modPath);
    });
    const mod = moduleByPath.get(modPath);
    let bannerHtml = "";
    if (mod) {
      const impLocal = (mod.imports_local || []).map((i) => `<span class="pill accent">${esc(i)}</span>`).join("");
      const impExt = (mod.imports_external || []).slice(0, 10).map((i) => `<span class="pill">${esc(i)}</span>`).join("");
      bannerHtml = `
        <div class="meta-banner-top">
          <span class="pill info">${esc(mod.dotted)}</span>
          ${mod.doc ? `<span class="meta-doc">${esc(mod.doc)}</span>` : ""}
        </div>
        ${impLocal || impExt ? `<div class="pill-row" style="margin-top:5px;"><span class="muted" style="font-size:11px;">imports:</span>${impLocal}${impExt}</div>` : ""}
      `;
    }
    loadSplitPreview(previewPane, modPath, { jumpLine, bannerHtml });
  }

  function renderNavList() {
    const q = filterText.trim().toLowerCase();
    privBtn.hidden = activeSubtab !== "symbols";

    if (activeSubtab === "modules") {
      const blocks = [];
      (tree.packages || []).forEach((pkg) => {
        const mods = (pkg.modules || []).filter((m) => {
          if (!q) return true;
          return (
            m.name.toLowerCase().includes(q) ||
            m.dotted.toLowerCase().includes(q) ||
            (m.doc || "").toLowerCase().includes(q) ||
            (m.symbols || []).some((s) => s.name.toLowerCase().includes(q))
          );
        });
        if (!mods.length) return;
        const isRootPkg = !pkg.rel_dir;
        const headerHtml = `
          <div class="pkg-group-header">
            <div class="row-left">
              ${fileIcon({ is_dir: true, name: pkg.name })}
              <span class="pkg-group-title">${esc(pkg.dotted)}</span>
              <span class="muted">(${mods.length})</span>
            </div>
            ${!isRootPkg ? `<button type="button" class="tool-btn pkg-drill-btn" data-path="${esc(pkg.path)}" title="Focus this subpackage">Drill</button>` : ""}
          </div>
          ${pkg.doc ? `<div class="pkg-group-doc muted">${esc(pkg.doc)}</div>` : ""}
        `;
        const rowsHtml = mods
          .map(
            (m) => `
          <div class="nav-item ${m.path === selectedPath ? "is-selected" : ""}" data-path="${esc(m.path)}">
            <div class="nav-item-top">
              <div class="row-left">
                ${fileIcon(m)}
                <span class="row-name ft-python">${esc(m.name)}</span>
              </div>
              <div class="nav-item-badges">
                ${m.class_count ? `<span class="mini-badge cls">${m.class_count}C</span>` : ""}
                ${m.func_count ? `<span class="mini-badge fn">${m.func_count}f</span>` : ""}
                <span class="muted">${m.lines}L</span>
              </div>
            </div>
            ${m.doc ? `<div class="nav-item-sub muted">${esc(m.doc)}</div>` : ""}
          </div>`
          )
          .join("");
        blocks.push(`<div class="pkg-group">${headerHtml}${rowsHtml}</div>`);
      });
      listEl.innerHTML = blocks.join("") || '<div class="empty-box">No matching Python modules.</div>';

      listEl.querySelectorAll(".nav-item").forEach((el) => {
        el.addEventListener("click", () => openModulePreview(el.dataset.path));
        el.addEventListener("dblclick", () => openExternal(el.dataset.path, "editor"));
      });
      listEl.querySelectorAll(".pkg-drill-btn").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          navigateTo(btn.dataset.path, { mode: "dashboard" });
        });
      });
      return;
    }

    if (activeSubtab === "symbols") {
      const syms = (tree.symbols || []).filter((s) => {
        if (!showPrivate && s.private) return false;
        if (!q) return true;
        return (
          s.name.toLowerCase().includes(q) ||
          s.module.toLowerCase().includes(q) ||
          (s.doc || "").toLowerCase().includes(q)
        );
      });
      listEl.innerHTML =
        syms
          .slice(0, 250)
          .map(
            (s) => `
        <div class="nav-item ${s.path === selectedPath ? "is-selected" : ""}" data-path="${esc(s.path)}" data-line="${s.line}">
          <div class="nav-item-top">
            <div class="row-left">
              <span class="mini-badge ${s.kind === "class" ? "cls" : "fn"}">${s.kind === "class" ? "C" : "f"}</span>
              <span class="row-name">${esc(s.name)}</span>
            </div>
            <span class="muted">:${s.line}</span>
          </div>
          <div class="nav-item-sub muted">${esc(s.rel_path)}${s.doc ? ` · ${esc(s.doc)}` : ""}</div>
        </div>`
          )
          .join("") || '<div class="empty-box">No matching symbols.</div>';

      listEl.querySelectorAll(".nav-item").forEach((el) => {
        el.addEventListener("click", () =>
          openModulePreview(el.dataset.path, { jumpLine: el.dataset.line })
        );
      });
      return;
    }

    if (activeSubtab === "tests") {
      const tests = (tree.test_files || []).filter(
        (tf) => !q || tf.rel_path.toLowerCase().includes(q)
      );
      listEl.innerHTML =
        tests
          .map(
            (tf) => `
        <div class="nav-item ${tf.path === selectedPath ? "is-selected" : ""}" data-path="${esc(tf.path)}">
          <div class="nav-item-top">
            <div class="row-left">
              ${fileIcon({ name: tf.name, file_kind: "python" })}
              <span class="row-name ft-shell">${esc(tf.rel_path)}</span>
            </div>
          </div>
        </div>`
          )
          .join("") || '<div class="empty-box">No matching test files.</div>';
      listEl.querySelectorAll(".nav-item").forEach((el) => {
        el.addEventListener("click", () => openModulePreview(el.dataset.path));
      });
    }
  }

  document.getElementById("src-back-repo")?.addEventListener("click", () =>
    navigateTo(tree.repo_root, { mode: "dashboard" })
  );
  document.getElementById("src-jump-docsrc")?.addEventListener("click", () =>
    navigateTo(docsrcEntry.path, { mode: "dashboard" })
  );
  document.getElementById("src-jump-tests")?.addEventListener("click", () =>
    navigateTo(tree.tests_dir, { mode: "files" })
  );
  document.getElementById("src-open-files")?.addEventListener("click", () =>
    navigateTo(tree.effective_root, { mode: "files" })
  );

  container.querySelectorAll(".src-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeSubtab = btn.dataset.tab;
      container.querySelectorAll(".src-tab").forEach((b) => b.classList.toggle("is-active", b === btn));
      renderNavList();
    });
  });

  document.getElementById("src-filter")?.addEventListener("input", (e) => {
    filterText = e.target.value;
    renderNavList();
  });

  privBtn?.addEventListener("click", () => {
    showPrivate = !showPrivate;
    privBtn.classList.toggle("is-on", showPrivate);
    renderNavList();
  });

  container.querySelectorAll(".src-script-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      const modPart = (btn.dataset.target || "").split(":")[0];
      const hit = Array.from(moduleByPath.values()).find((m) => m.dotted === modPart);
      if (hit) openModulePreview(hit.path);
      else showToast(`Target: ${btn.dataset.target}`, { ttl: 2400 });
    });
  });

  renderNavList();
  if (selectedPath) openModulePreview(selectedPath);
}

// ---- Dedicated docsrc/ Documentation & Codex Navigator ----
function renderDocsrcDashboard(container, data, tree) {
  const r = data.repo;
  const subtrees = data.subtrees || [];
  const srcEntry = subtrees.find((s) => s.name === "src");
  const caps = r.capabilities || [];
  const hasFolio = caps.includes("folio_scans") || caps.includes("folio_review");
  const folioSess = tree.folio_session || data.folio_session || null;
  const siteUrl = tree.site_url || data.site?.url || null;
  const t = tree.totals || {};
  let activeSubtab = "structure";
  let filterText = "";
  let selectedPath = tree.default_file || null;

  const pageByPath = new Map();
  (tree.pages || []).forEach((p) => pageByPath.set(p.path, p));

  const isNested = Boolean(tree.rel_subpath);
  const statusCls =
    tree.docs_status === "fresh" ? "ok" : tree.docs_status === "none" ? "" : "warn";

  container.innerHTML = `
    <div class="explorer-shell">
      <div class="explorer-top">
        <div class="dash-header" style="margin-bottom:8px;">
          <div class="dash-title-wrap">
            ${r.medallion_path ? `<img class="dash-medallion" style="width:40px;height:40px;" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="" />` : ""}
            <div>
              <h1 class="dash-title" style="font-size:16px;">
                ${esc(tree.title)}
                ${tree.layout ? `<span class="pill accent">layout:${esc(tree.layout)}</span>` : ""}
                <span class="pill ${statusCls}">docs:${esc(tree.docs_status)}</span>
              </h1>
              <div class="pill-row" style="margin-top:4px;">
                <span class="muted" style="font-size:11px;">${esc(r.name)}/docsrc${tree.rel_subpath ? `/${esc(tree.rel_subpath)}` : ""}</span>
                <span class="pill">${t.sections || 0} sections</span>
                <span class="pill accent">${t.total_pages || 0} pages</span>
                ${t.svgs ? `<span class="pill info">${t.svgs} SVGs</span>` : ""}
                ${t.images ? `<span class="pill">${t.images} images</span>` : ""}
                <span class="muted" style="font-size:11px;">${tree.elapsed_ms} ms</span>
              </div>
            </div>
          </div>
          <div class="toolbar-group">
            ${isNested ? `<button id="doc-parent-sec" class="pill-btn">↑ Parent Section</button>` : ""}
            <button id="doc-back-repo" class="pill-btn">Repo Cockpit</button>
            ${srcEntry ? `<button id="doc-jump-src" class="pill-btn">src/</button>` : ""}
            <button id="doc-build-btn" class="pill-btn accent" title="Run publish.build in this repo">Build Docs</button>
            ${siteUrl ? `<button id="doc-open-site" class="pill-btn ok" title="Open built website served by clerkd (Shift+Click for browser)">Website ↗</button>` : ""}
            ${hasFolio ? `<button id="doc-open-folio" class="pill-btn info" title="Launch or focus Folio Review viewer (Shift+Click for browser)">${folioSess ? `Folio :${esc(folioSess.port)}` : "Folio Viewer"}</button>` : ""}
            <button id="doc-open-gallery" class="pill-btn">Gallery (wi)</button>
            <button id="doc-open-files" class="pill-btn">Files (wf)</button>
          </div>
        </div>
      </div>

      <div class="split-explorer">
        <div class="explorer-nav">
          <div class="explorer-nav-bar">
            <div class="preset-pills">
              <button class="preset-btn doc-tab is-active" data-tab="structure">Structure (${(tree.sections || []).length + (tree.pages || []).length})</button>
              ${(tree.plates || []).length ? `<button class="preset-btn doc-tab" data-tab="plates">Plates &amp; SVGs (${tree.plates.length})</button>` : ""}
            </div>
            <div class="explorer-filter-row">
              <input id="doc-filter" class="explorer-search" type="text" placeholder="Filter titles, sections, filenames..." />
            </div>
          </div>
          <div id="doc-nav-list" class="explorer-nav-list"></div>
        </div>
        <div id="doc-preview-pane" class="miller-preview explorer-preview">
          <div class="empty-box">Select a page, section, or SVG plate to inspect</div>
        </div>
      </div>
    </div>
  `;

  const listEl = document.getElementById("doc-nav-list");
  const previewPane = document.getElementById("doc-preview-pane");

  function openDocPreview(filePath) {
    selectedPath = filePath;
    listEl.querySelectorAll(".nav-item").forEach((el) => {
      el.classList.toggle("is-selected", el.dataset.path === filePath);
    });
    const pg = pageByPath.get(filePath);
    let bannerHtml = "";
    if (pg) {
      const metaPills = Object.entries(pg.meta || {})
        .slice(0, 6)
        .map(([k, v]) => `<span class="pill">${esc(k)}: ${esc(v)}</span>`)
        .join("");
      const imgBtns = (pg.image_refs || [])
        .map(
          (imgPath) =>
            `<button type="button" class="tool-btn accent doc-plate-jump" data-path="${esc(imgPath)}" title="Preview referenced diagram">${esc(basename(imgPath))}</button>`
        )
        .join("");
      const builtPageBtn = pg.site_page_url
        ? `<button type="button" class="tool-btn ok doc-open-built-page" data-subpath="${esc(pg.built_rel || "")}" data-url="${esc(pg.site_page_url)}" title="Open this built HTML page served by clerkd (Shift+Click for browser)">View Built Page ↗</button>`
        : pg.built_html
          ? '<span class="pill ok">html built</span>'
          : "";
      bannerHtml = `
        <div class="meta-banner-top">
          <strong>${esc(pg.title)}</strong>
          ${builtPageBtn}
          ${metaPills}
        </div>
        ${
          imgBtns
            ? `<div class="toolbar-group" style="margin-top:6px;"><span class="muted" style="font-size:11px;">Referenced plates:</span>${imgBtns}</div>`
            : ""
        }
      `;
    }
    loadSplitPreview(previewPane, filePath, {
      bannerHtml,
      onAfterRender: (pane) => {
        pane.querySelectorAll(".doc-plate-jump").forEach((btn) => {
          btn.addEventListener("click", () => openPlatePreview(btn.dataset.path, filePath));
        });
        pane.querySelector(".doc-open-built-page")?.addEventListener("click", (e) => {
          const btn = e.currentTarget;
          const target = e.shiftKey ? (isPhotonApp() ? "browser" : "app") : null;
          launchRepoSite(tree.repo_root, {
            target,
            subpath: btn.dataset.subpath || "",
            relUrl: btn.dataset.url || null,
          });
        });
      },
    });
  }

  function openPlatePreview(platePath, returnToDocPath = null) {
    selectedPath = platePath;
    listEl.querySelectorAll(".nav-item").forEach((el) => {
      el.classList.toggle("is-selected", el.dataset.path === platePath);
    });
    const bannerHtml = returnToDocPath
      ? `<div class="toolbar-group"><button type="button" class="tool-btn accent doc-return-btn">← Back to ${esc(basename(returnToDocPath))}</button></div>`
      : "";
    loadSplitPreview(previewPane, platePath, {
      bannerHtml,
      onAfterRender: (pane) => {
        pane.querySelector(".doc-return-btn")?.addEventListener("click", () => {
          if (returnToDocPath) openDocPreview(returnToDocPath);
        });
      },
    });
  }

  function renderNavList() {
    const q = filterText.trim().toLowerCase();

    if (activeSubtab === "structure") {
      const secs = (tree.sections || []).filter((s) => {
        if (!q) return true;
        return (
          s.title.toLowerCase().includes(q) ||
          s.name.toLowerCase().includes(q) ||
          (s.summary || "").toLowerCase().includes(q)
        );
      });
      const pages = (tree.pages || []).filter((p) => {
        if (!q) return true;
        return (
          p.title.toLowerCase().includes(q) ||
          p.name.toLowerCase().includes(q) ||
          (p.summary || "").toLowerCase().includes(q)
        );
      });

      const sectionsBlock = secs.length
        ? `
        <div class="pkg-group">
          <div class="pkg-group-header">
            <span class="pkg-group-title">Sections (${secs.length})</span>
            <span class="muted">Click to drill in</span>
          </div>
          ${secs
            .map(
              (s) => `
            <div class="nav-item doc-section-item" data-path="${esc(s.path)}">
              <div class="nav-item-top">
                <div class="row-left">
                  ${fileIcon({ is_dir: true, name: s.name })}
                  <span class="doc-item-title">${esc(s.title)}</span>
                </div>
                <div class="nav-item-badges">
                  ${s.layout ? `<span class="mini-badge cls">${esc(s.layout)}</span>` : ""}
                  <span class="mini-badge fn">${s.page_count}p</span>
                  ${s.svg_count ? `<span class="mini-badge cls">${s.svg_count} svg</span>` : ""}
                  ${s.index_path ? `<button type="button" class="tool-btn doc-peek-idx" data-path="${esc(s.index_path)}" title="Preview ${esc(s.name)}/index.rst">Peek</button>` : ""}
                </div>
              </div>
              <div class="nav-item-sub muted">${esc(s.name)}/${s.summary ? ` · ${esc(s.summary)}` : ""}</div>
            </div>`
            )
            .join("")}
        </div>`
        : "";

      const pagesBlock = pages.length
        ? `
        <div class="pkg-group">
          <div class="pkg-group-header">
            <span class="pkg-group-title">Pages (${pages.length})</span>
            <span class="muted">Click to read</span>
          </div>
          ${pages
            .map(
              (p) => `
            <div class="nav-item doc-page-item ${p.path === selectedPath ? "is-selected" : ""}" data-path="${esc(p.path)}">
              <div class="nav-item-top">
                <div class="row-left">
                  ${fileIcon({ name: p.name, file_kind: p.is_folio ? "rst_codex" : p.ext === ".md" ? "markdown" : "rst_doc" })}
                  <span class="doc-item-title">${esc(p.title)}</span>
                </div>
                <div class="nav-item-badges">
                  ${p.image_refs?.length ? `<span class="mini-badge cls">${p.image_refs.length} fig</span>` : ""}
                  <span class="muted">${esc(p.name)}</span>
                </div>
              </div>
              ${p.summary ? `<div class="nav-item-sub muted">${esc(p.summary)}</div>` : ""}
            </div>`
            )
            .join("")}
        </div>`
        : "";

      listEl.innerHTML =
        sectionsBlock + pagesBlock || '<div class="empty-box">No matching sections or pages.</div>';

      listEl.querySelectorAll(".doc-section-item").forEach((el) => {
        el.addEventListener("click", (e) => {
          if (e.target.closest(".doc-peek-idx")) return;
          navigateTo(el.dataset.path, { mode: "dashboard" });
        });
        el.addEventListener("auxclick", (e) => {
          if (e.button === 1) {
            e.preventDefault();
            addNewTab(el.dataset.path, "dashboard");
          }
        });
      });
      listEl.querySelectorAll(".doc-peek-idx").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          openDocPreview(btn.dataset.path);
        });
      });
      listEl.querySelectorAll(".doc-page-item").forEach((el) => {
        el.addEventListener("click", () => openDocPreview(el.dataset.path));
        el.addEventListener("dblclick", () => openExternal(el.dataset.path, "editor"));
      });
      return;
    }

    if (activeSubtab === "plates") {
      const plates = (tree.plates || []).filter(
        (pl) => !q || pl.rel_path.toLowerCase().includes(q)
      );
      listEl.innerHTML =
        plates
          .map(
            (pl) => `
        <div class="nav-item ${pl.path === selectedPath ? "is-selected" : ""}" data-path="${esc(pl.path)}">
          <div class="nav-item-top">
            <div class="row-left">
              ${fileIcon({ name: pl.name, file_kind: "media_svg" })}
              <span class="row-name ft-svg">${esc(pl.name)}</span>
            </div>
          </div>
          <div class="nav-item-sub muted">${esc(pl.rel_path)}</div>
        </div>`
          )
          .join("") || '<div class="empty-box">No matching SVG plates.</div>';
      listEl.querySelectorAll(".nav-item").forEach((el) => {
        el.addEventListener("click", () => openPlatePreview(el.dataset.path));
        el.addEventListener("dblclick", () => openExternal(el.dataset.path, "svxiv"));
      });
    }
  }

  document.getElementById("doc-parent-sec")?.addEventListener("click", () =>
    navigateTo(parentPath(tree.path), { mode: "dashboard" })
  );
  document.getElementById("doc-back-repo")?.addEventListener("click", () =>
    navigateTo(tree.repo_root, { mode: "dashboard" })
  );
  document.getElementById("doc-jump-src")?.addEventListener("click", () =>
    navigateTo(srcEntry.path, { mode: "dashboard" })
  );
  document.getElementById("doc-build-btn")?.addEventListener("click", async () => {
    await runRegisteredAction("publish.build", {}, false);
    loadCurrentView({ refresh: true });
  });
  document.getElementById("doc-open-site")?.addEventListener("click", (e) => {
    const target = e.shiftKey ? (isPhotonApp() ? "browser" : "app") : null;
    launchRepoSite(tree.repo_root, { target, relUrl: siteUrl });
  });
  document.getElementById("doc-open-folio")?.addEventListener("click", (e) => {
    const target = e.shiftKey ? (isPhotonApp() ? "browser" : "app") : null;
    launchRepoFolio(tree.repo_root, { target });
  });
  document.getElementById("doc-open-gallery")?.addEventListener("click", () => setMode("gallery"));
  document.getElementById("doc-open-files")?.addEventListener("click", () => setMode("files"));

  container.querySelectorAll(".doc-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeSubtab = btn.dataset.tab;
      container.querySelectorAll(".doc-tab").forEach((b) => b.classList.toggle("is-active", b === btn));
      renderNavList();
    });
  });

  document.getElementById("doc-filter")?.addEventListener("input", (e) => {
    filterText = e.target.value;
    renderNavList();
  });

  renderNavList();
  if (selectedPath) openDocPreview(selectedPath);
}

// ---- 2. Ranger 3-Column Miller View ----
async function loadMillerView() {
  const tab = activeTab();
  const data = await apiGet(
    `/api/list?path=${encodeURIComponent(tab.path)}&show_hidden=${tab.showHidden}&flatten=${tab.flatten}`
  );
  state.listData = data;
  renderChrome(data.context);

  document.getElementById("btn-hidden").classList.toggle("is-on", tab.showHidden);
  document.getElementById("btn-flatten").classList.toggle("is-on", tab.flatten);
  updateClipboardIndicator();

  renderMillerColumns();
}

function getFilteredMillerItems() {
  const tab = activeTab();
  const items = state.listData?.items || [];
  if (!tab.filter) return items;
  const q = tab.filter.toLowerCase();
  return items.filter((e) => e.name.toLowerCase().includes(q));
}

// ---- Crisp Inline-SVG File Type Icons & Semantic Colors ----
const FILE_ICON_SVGS = {
  dir: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"><path d="M1.8 4.2c0-.7.5-1.2 1.2-1.2h3.1l1.4 1.5H13c.7 0 1.2.5 1.2 1.2v6.6c0 .7-.5 1.2-1.2 1.2H3c-.7 0-1.2-.5-1.2-1.2V4.2z" fill="currentColor" fill-opacity="0.16"/></svg>',
  gitDir: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><path d="M1.8 4.2c0-.7.5-1.2 1.2-1.2h3.1l1.4 1.5H13c.7 0 1.2.5 1.2 1.2v6.6c0 .7-.5 1.2-1.2 1.2H3c-.7 0-1.2-.5-1.2-1.2V4.2z" fill="currentColor" fill-opacity="0.18"/><path d="M8 6.8l2 2-2 2-2-2 2-2z" fill="currentColor" stroke="none"/></svg>',
  python: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M5.2 6.8V4.2c0-1 .9-1.7 2.8-1.7s2.8.7 2.8 1.7v2.4c0 .9-.7 1.4-1.6 1.4H6.8c-.9 0-1.6.5-1.6 1.4v2.4c0 1 .9 1.7 2.8 1.7s2.8-.7 2.8-1.7V9.2"/><circle cx="7" cy="4.4" r="0.7" fill="currentColor" stroke="none"/><circle cx="9" cy="11.6" r="0.7" fill="currentColor" stroke="none"/></svg>',
  rust: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"><circle cx="8" cy="8" r="3.4"/><path d="M8 2.2v1.6M8 12.2v1.6M2.2 8h1.6M12.2 8h1.6M3.9 3.9l1.1 1.1M11 11l1.1 1.1M12.1 3.9L11 5M5 11l-1.1 1.1" stroke-linecap="round"/></svg>',
  js: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="2.2" width="11.6" height="11.6" rx="2" fill="currentColor" fill-opacity="0.14"/><path d="M6.6 5.6v4.1c0 .8-.5 1.3-1.3 1.3-.4 0-.7-.1-.9-.3M11.4 6.5c-.3-.5-.8-.8-1.5-.8-.8 0-1.3.4-1.3 1 0 .6.4.9 1.3 1.1l.4.1c.8.2 1.2.6 1.2 1.2 0 .8-.7 1.3-1.6 1.3-.8 0-1.4-.3-1.7-.9"/></svg>',
  ts: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="2.2" width="11.6" height="11.6" rx="2" fill="currentColor" fill-opacity="0.14"/><path d="M4.4 5.8h3.4M6.1 5.8v4.8M11.6 6.6c-.3-.5-.8-.8-1.4-.8-.7 0-1.2.4-1.2 1 0 .6.4.9 1.2 1.1l.4.1c.7.2 1.1.5 1.1 1.1 0 .8-.6 1.3-1.5 1.3-.7 0-1.3-.3-1.6-.8"/></svg>',
  html: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M5.5 4.4L2.2 8l3.3 3.6M10.5 4.4L13.8 8l-3.3 3.6M8.9 3.6L7.1 12.4"/></svg>',
  css: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round"><path d="M6.2 2.8L4.8 13.2M11.2 2.8L9.8 13.2M3 5.8h10.4M2.6 10.2H13"/></svg>',
  shell: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2.6" width="12" height="10.8" rx="1.8" fill="currentColor" fill-opacity="0.12"/><path d="M4.8 6.2L7.2 8 4.8 9.8M8.4 10.2h2.8"/></svg>',
  codex: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M8 4.2C6.7 3.3 4.6 3 2.5 3.3v8.8c2.1-.3 4.2 0 5.5.9 1.3-.9 3.4-1.2 5.5-.9V3.3c-2.1-.3-4.2 0-5.5.9z" fill="currentColor" fill-opacity="0.15"/><path d="M8 4.2v8.8"/></svg>',
  rst: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M3.4 2.2h6.2l3 3v8.6H3.4V2.2z" fill="currentColor" fill-opacity="0.12"/><path d="M9.6 2.2v3h3M5.4 7.6h5.2M5.4 9.8h5.2M5.4 12h3.4"/></svg>',
  markdown: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="1.8" y="3.2" width="12.4" height="9.6" rx="1.6" fill="currentColor" fill-opacity="0.12"/><path d="M3.8 10.2V5.8l2 2.3 2-2.3v4.4M11.2 5.8v4.2M9.8 8.6l1.4 1.6 1.4-1.6"/></svg>',
  pdf: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M3.4 2.2h6.2l3 3v8.6H3.4V2.2z" fill="currentColor" fill-opacity="0.16"/><path d="M9.6 2.2v3h3"/><path d="M5.4 10.6c1.4-2.6 2.6-3.8 3.6-1.2.7 1.7-2.6 1.8-3.6 1.2z"/></svg>',
  tex: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12.2 3.2H4.2l4.4 4.8-4.4 4.8h8"/></svg>',
  svg: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><path d="M8 2l5.6 6L8 14 2.4 8 8 2z" fill="currentColor" fill-opacity="0.16"/><circle cx="8" cy="8" r="1.8" fill="currentColor" stroke="none"/></svg>',
  medallion: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"><circle cx="8" cy="8" r="5.6" fill="currentColor" fill-opacity="0.16"/><circle cx="8" cy="8" r="2.6"/><circle cx="8" cy="8" r="0.8" fill="currentColor" stroke="none"/></svg>',
  image: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="2.6" width="11.6" height="10.8" rx="1.6" fill="currentColor" fill-opacity="0.14"/><circle cx="5.7" cy="6.1" r="1.1" fill="currentColor" stroke="none"/><path d="M2.6 11.4l3.3-3.1 2.4 2.2 1.8-1.6 3.3 2.5"/></svg>',
  video: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><rect x="2" y="3" width="12" height="10" rx="1.8" fill="currentColor" fill-opacity="0.14"/><path d="M6.6 5.8l4 2.2-4 2.2V5.8z" fill="currentColor" stroke="none"/></svg>',
  audio: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6.4 11.4V4.2l6.4-1.4v7.2"/><circle cx="4.8" cy="11.6" r="1.6" fill="currentColor" fill-opacity="0.25"/><circle cx="11.2" cy="10.2" r="1.6" fill="currentColor" fill-opacity="0.25"/></svg>',
  studio: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="5.6" width="11.6" height="7.6" rx="1.4" fill="currentColor" fill-opacity="0.14"/><path d="M2.4 5.6l1.8-2.6h9.4l-1.8 2.6M6 3l-1.4 2.6M9.6 3L8.2 5.6"/></svg>',
  cad: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><path d="M8 2.2l5 2.9v5.8L8 13.8l-5-2.9V5.1L8 2.2z" fill="currentColor" fill-opacity="0.14"/><path d="M8 8l5-2.9M8 8L3 5.1M8 8v5.8"/></svg>',
  json: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M5.8 3.2c-1.1 0-1.6.6-1.6 1.6v1.6c0 .8-.5 1.4-1.2 1.6.7.2 1.2.8 1.2 1.6v1.6c0 1 .5 1.6 1.6 1.6M10.2 3.2c1.1 0 1.6.6 1.6 1.6v1.6c0 .8.5 1.4 1.2 1.6-.7.2-1.2.8-1.2 1.6v1.6c0 1-.5 1.6-1.6 1.6"/></svg>',
  config: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"><path d="M2.6 4.4h10.8M2.6 8h10.8M2.6 11.6h10.8"/><circle cx="5.6" cy="4.4" r="1.4" fill="var(--ui-bg)"/><circle cx="10.4" cy="8" r="1.4" fill="var(--ui-bg)"/><circle cx="6.8" cy="11.6" r="1.4" fill="var(--ui-bg)"/></svg>',
  data: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><rect x="2.2" y="2.8" width="11.6" height="10.4" rx="1.4" fill="currentColor" fill-opacity="0.12"/><path d="M2.2 6.2h11.6M2.2 9.6h11.6M6.4 6.2v7"/></svg>',
  archive: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="2.4" y="3" width="11.2" height="10.2" rx="1.4" fill="currentColor" fill-opacity="0.14"/><path d="M2.4 6.2h11.2M6.4 9h3.2"/></svg>',
  lock: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="3.4" y="7.2" width="9.2" height="6.2" rx="1.3" fill="currentColor" fill-opacity="0.14"/><path d="M5.4 7.2V5.4a2.6 2.6 0 0 1 5.2 0v1.8"/></svg>',
  text: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M3.4 2.2h6.2l3 3v8.6H3.4V2.2z" fill="currentColor" fill-opacity="0.10"/><path d="M9.6 2.2v3h3M5.4 7.8h5.2M5.4 10.4h3.8"/></svg>',
  other: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><path d="M3.6 2.2h5.8l3 3v8.6H3.6V2.2z" fill="currentColor" fill-opacity="0.08"/><path d="M9.4 2.2v3h3"/></svg>',
};

function classifyFileVisual(entry) {
  if (!entry) return { icon: "other", cls: "ft-other", isDot: false };
  const name = entry.name || basename(entry.path || "");
  const lower = name.toLowerCase();
  const isDot = lower.startsWith(".");
  if (entry.is_dir || entry.kind === "directory" || entry.file_kind === "dir") {
    return entry.has_git
      ? { icon: "gitDir", cls: "ft-git-dir", isDot }
      : { icon: "dir", cls: "ft-dir", isDot };
  }

  const dotIdx = lower.lastIndexOf(".");
  const ext = dotIdx > 0 ? lower.slice(dotIdx) : "";
  const fk = entry.file_kind || "";

  if (fk === "medallion_svg" || lower === "medallion.svg") return { icon: "medallion", cls: "ft-svg", isDot };
  if (fk === "folio_svg" || fk === "media_svg" || ext === ".svg" || ext === ".svgz") return { icon: "svg", cls: "ft-svg", isDot };
  if (fk === "folio_scan" || fk === "media_image" || [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".tif", ".tiff", ".ico"].includes(ext)) {
    return { icon: "image", cls: "ft-image", isDot };
  }
  if (fk === "media_video" || [".mp4", ".mkv", ".mov", ".webm", ".avi"].includes(ext)) return { icon: "video", cls: "ft-video", isDot };
  if (fk === "media_audio" || fk === "music_manifest" || [".wav", ".flac", ".ogg", ".mp3", ".m4a", ".opus", ".csml", ".mid", ".sf2", ".aup4"].includes(ext)) {
    return { icon: "audio", cls: "ft-audio", isDot };
  }
  if (fk === "studio_script" || ext === ".scr") return { icon: "studio", cls: "ft-studio", isDot };
  if (fk === "cad_model" || [".fcstd", ".fcbak", ".fcmat", ".step", ".stp", ".stl", ".obj"].includes(ext)) {
    return { icon: "cad", cls: "ft-cad", isDot };
  }
  if (fk === "python" || ext === ".py" || ext === ".pyi") return { icon: "python", cls: "ft-python", isDot };
  if (fk === "rust" || ext === ".rs") return { icon: "rust", cls: "ft-rust", isDot };
  if ([".js", ".mjs", ".cjs", ".jsx"].includes(ext)) return { icon: "js", cls: "ft-js", isDot };
  if ([".ts", ".tsx"].includes(ext)) return { icon: "ts", cls: "ft-ts", isDot };
  if ([".html", ".htm", ".j2", ".jinja", ".jinja2", ".xml"].includes(ext)) return { icon: "html", cls: "ft-html", isDot };
  if ([".css", ".scss", ".sass", ".less"].includes(ext)) return { icon: "css", cls: "ft-css", isDot };
  if ([".sh", ".bash", ".zsh", ".fish"].includes(ext) || ["makefile", "gnumakefile", "dockerfile", "containerfile", "justfile", ".bashrc", ".zshrc", ".profile", ".functions", ".aliases", ".exports"].includes(lower)) {
    return { icon: "shell", cls: "ft-shell", isDot };
  }
  if (fk === "rst_codex") return { icon: "codex", cls: "ft-codex", isDot };
  if (fk === "rst_doc" || ext === ".rst") return { icon: "rst", cls: "ft-rst", isDot };
  if (fk === "markdown" || ext === ".md" || ext === ".markdown") return { icon: "markdown", cls: "ft-markdown", isDot };
  if (fk === "pdf" || ext === ".pdf") return { icon: "pdf", cls: "ft-pdf", isDot };
  if (ext === ".tex" || ext === ".bib") return { icon: "tex", cls: "ft-tex", isDot };
  if (ext === ".json" || ext === ".jsonl") return { icon: "json", cls: "ft-json", isDot };
  if ([".toml", ".yaml", ".yml", ".ini", ".cfg", ".conf", ".service", ".timer", ".socket", ".desktop", ".env"].includes(ext) || lower === ".env" || lower.endsWith(".conf")) {
    return { icon: "config", cls: "ft-config", isDot };
  }
  if ([".csv", ".tsv", ".sql", ".db", ".sqlite", ".sqlite3"].includes(ext)) return { icon: "data", cls: "ft-data", isDot };
  if ([".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".epub", ".whl"].includes(ext)) return { icon: "archive", cls: "ft-archive", isDot };
  if (ext === ".lock" || [".gitignore", ".gitattributes", ".gitmodules", ".editorconfig"].includes(lower)) {
    return { icon: "lock", cls: "ft-lock", isDot };
  }
  if ([".txt", ".log", ".diff", ".patch"].includes(ext) || ["license", "copying", "readme"].includes(lower)) {
    return { icon: "text", cls: "ft-text", isDot };
  }
  return { icon: "other", cls: "ft-other", isDot };
}

function fileIcon(entry) {
  const vis = classifyFileVisual(entry);
  return `<span class="row-icon ${vis.cls}" aria-hidden="true">${FILE_ICON_SVGS[vis.icon] || FILE_ICON_SVGS.other}</span>`;
}

function fileNameClass(entry) {
  const vis = classifyFileVisual(entry);
  const parts = ["row-name", vis.cls];
  if (entry.is_dir) parts.push("is-dir");
  if (entry.has_git) parts.push("is-git");
  if (entry.is_symlink) parts.push("is-symlink");
  if (vis.isDot) parts.push("is-dotfile");
  return parts.join(" ");
}

function renderMillerColumns() {
  const tab = activeTab();
  const data = state.listData;
  if (!data) return;

  // Column 1: Parent
  const colParent = document.getElementById("col-parent");
  colParent.innerHTML = "";
  (data.parent_items || []).forEach((item) => {
    const row = document.createElement("div");
    const isCur = item.path === data.path;
    row.className = `miller-row ${isCur ? "is-selected" : ""}`;
    row.innerHTML = `
      <div class="row-left">
        ${fileIcon(item)}
        <span class="${fileNameClass(item)}">${esc(item.name)}</span>
      </div>
    `;
    row.addEventListener("click", () => {
      if (item.is_dir) navigateTo(item.path, { mode: "files" });
    });
    colParent.appendChild(row);
  });
  colParent.querySelector(".miller-row.is-selected")?.scrollIntoView({ block: "nearest" });

  // Column 2: Current
  const items = getFilteredMillerItems();
  if (tab.selectedPath) {
    const found = items.findIndex((x) => x.path === tab.selectedPath);
    if (found >= 0) tab.selectedIndex = found;
    tab.selectedPath = null;
  }
  tab.selectedIndex = Math.min(tab.selectedIndex, Math.max(0, items.length - 1));

  const colCur = document.getElementById("col-current");
  colCur.innerHTML = "";
  const markedSet = new Set(tab.marked);
  const clipSet = new Set(state.clipboard.paths || []);

  if (items.length === 0) {
    colCur.innerHTML = '<div class="empty-box">Empty directory</div>';
    document.getElementById("col-preview").innerHTML = '<div class="empty-box">Nothing selected</div>';
    return;
  }

  items.forEach((item, idx) => {
    const row = document.createElement("div");
    const classes = ["miller-row"];
    if (idx === tab.selectedIndex) classes.push("is-selected");
    if (markedSet.has(item.path)) classes.push("is-marked");
    if (clipSet.has(item.path)) {
      classes.push(state.clipboard.mode === "cut" ? "is-cut" : "is-yanked");
    }
    row.className = classes.join(" ");
    row.dataset.idx = String(idx);
    row.innerHTML = `
      <div class="row-left">
        ${fileIcon(item)}
        <span class="${fileNameClass(item)}">${esc(item.name)}</span>
      </div>
      <span class="row-meta">${item.has_git ? '<span class="mini-git-tag">git</span>' : fmtBytes(item.size_bytes)}</span>
    `;
    row.addEventListener("click", () => {
      tab.selectedIndex = idx;
      renderMillerColumns();
    });
    row.addEventListener("dblclick", () => openMillerEntry(item));
    colCur.appendChild(row);
  });

  const selRow = colCur.querySelector(".miller-row.is-selected");
  selRow?.scrollIntoView({ block: "nearest" });

  const selected = items[tab.selectedIndex];
  if (selected) loadMillerPreview(selected.path);
}

function openMillerEntry(entry) {
  if (!entry) return;
  if (entry.is_dir) {
    navigateTo(entry.path, { mode: "files" });
  } else {
    openExternal(entry.path, "default");
  }
}

let previewSeq = 0;
async function loadMillerPreview(path) {
  const seq = ++previewSeq;
  const pane = document.getElementById("col-preview");
  stopEmbeddedMedia(pane);
  pane.innerHTML = '<div class="empty-box">Loading preview...</div>';
  try {
    const data = await apiGet(`/api/preview?path=${encodeURIComponent(path)}`);
    if (seq !== previewSeq) return;
    state.previewData = data;
    await renderMillerPreview(pane, data);
  } catch (err) {
    if (seq !== previewSeq) return;
    pane.innerHTML = `<div class="empty-box">Preview unavailable: ${esc(err.message)}</div>`;
  }
}

async function renderMillerPreview(pane, data) {
  if (data.kind === "svg") {
    const vb = data.meta?.viewbox ? data.meta.viewbox.join(" ") : "auto";
    pane.innerHTML = `
      <div class="preview-header">
        <div class="preview-title-group">
          ${fileIcon(data)}
          <strong>${esc(data.name)}</strong>
          <span class="pill accent">${esc(data.profile || "svg")}</span>
          <span class="muted">${fmtBytes(data.size_bytes)} · vb(${esc(vb)})</span>
        </div>
        <div class="toolbar-group">
          <button id="prev-svg-theme" class="tool-btn">Theme: ${esc(state.svgTheme)}</button>
          ${data.paired_url ? `<button id="prev-fac-toggle" class="tool-btn ${state.showFacsimile ? "is-on" : ""}">Facsimile</button>` : ""}
          <button id="prev-svxiv-pop" class="tool-btn accent">Pop-out svxiv</button>
        </div>
      </div>
      <div class="preview-body">
        <div class="svg-stage-box">
          ${data.paired_url && state.showFacsimile ? `<img class="facsimile-underlay" src="${esc(data.paired_url)}" style="opacity:${state.facsimileOpacity}" alt="facsimile" />` : ""}
          <div id="preview-svg-host" class="svg-shadow-host"></div>
        </div>
      </div>
    `;
    const host = document.getElementById("preview-svg-host");
    await mountSvgIntoShadow(host, data);
    document.getElementById("prev-svg-theme")?.addEventListener("click", cycleSvgTheme);
    document.getElementById("prev-fac-toggle")?.addEventListener("click", () => {
      state.showFacsimile = !state.showFacsimile;
      renderMillerPreview(pane, data);
    });
    document.getElementById("prev-svxiv-pop")?.addEventListener("click", () => openExternal(data.path, "svxiv"));
    return;
  }

  if (data.kind === "image") {
    pane.innerHTML = `
      <div class="preview-header">
        <div class="preview-title-group">${fileIcon(data)}<strong>${esc(data.name)}</strong> <span class="muted">${fmtBytes(data.size_bytes)}</span></div>
        <div class="toolbar-group">
          <button id="prev-svxiv-pop" class="tool-btn accent">Open in svxiv</button>
        </div>
      </div>
      <div class="preview-body">
        <img class="preview-raster" src="${esc(data.raw_url)}" alt="${esc(data.name)}" />
      </div>
    `;
    document.getElementById("prev-svxiv-pop")?.addEventListener("click", () => openExternal(data.path, "svxiv"));
    return;
  }

  if (data.kind === "video" || data.kind === "audio") {
    const tag = data.kind === "video" ? "video" : "audio";
    pane.innerHTML = `
      <div class="preview-header">
        <div class="preview-title-group">${fileIcon(data)}<strong>${esc(data.name)}</strong> <span class="muted">${fmtBytes(data.size_bytes)}</span></div>
        <button id="prev-mpv-pop" class="tool-btn accent">Open in mpv</button>
      </div>
      <div class="preview-body">
        <${tag} class="preview-media" controls src="${esc(data.raw_url)}"></${tag}>
      </div>
    `;
    document.getElementById("prev-mpv-pop")?.addEventListener("click", () => openExternal(data.path, "mpv"));
    return;
  }

  if (data.kind === "pdf") {
    pane.innerHTML = `
      <div class="preview-header">
        <div class="preview-title-group">${fileIcon(data)}<strong>${esc(data.name)}</strong> <span class="muted">${fmtBytes(data.size_bytes)}</span></div>
        <button id="prev-ext-pop" class="tool-btn">Open External</button>
      </div>
      <div class="preview-body">
        <iframe class="preview-pdf" src="${esc(data.raw_url)}" title="${esc(data.name)}"></iframe>
      </div>
    `;
    document.getElementById("prev-ext-pop")?.addEventListener("click", () => openExternal(data.path, "default"));
    return;
  }

  if (data.kind === "text") {
    const isProse = ["rst", "md", "markdown", "txt", "text"].includes((data.language || "").toLowerCase());
    const wrapped = state.codeWrap === null ? isProse : state.codeWrap;
    const vis = classifyFileVisual(data);
    const symbolChips = (data.symbols || []).map(
      (s) =>
        `<button type="button" class="pill info outline-jump" data-line="${s.line}" title="Jump to line ${s.line}">${esc(s.kind === "class" ? "C" : "f")} ${esc(s.name)}:${s.line}</button>`
    );
    const headingChips = (data.heading_items || []).length
      ? data.heading_items.map(
          (h) =>
            `<button type="button" class="pill accent outline-jump" data-line="${h.line}" title="Jump to line ${h.line}">${esc(h.text)}</button>`
        )
      : (data.headings || []).map((h) => `<span class="pill">${esc(h)}</span>`);
    const outlineChips = symbolChips.concat(headingChips).join("");
    const lineMeta = data.line_count ? `${data.line_count} lines · ` : "";
    const codeHtml = data.highlighted_html
      ? `<div class="code-viewer ${wrapped ? "code-view-wrap" : ""}"><div class="code-table">${data.highlighted_html}</div></div>`
      : `<pre class="code-preview">${esc(data.text || "")}</pre>`;

    pane.innerHTML = `
      <div class="preview-header">
        <div class="preview-title-group">
          ${fileIcon(data)}
          <strong>${esc(data.name)}</strong>
          <span class="pill lang-pill ${vis.cls}">${esc(data.lexer || data.language || "text")}</span>
          <span class="muted">${lineMeta}${fmtBytes(data.size_bytes)}${data.truncated ? " (truncated)" : ""}</span>
        </div>
        <div class="toolbar-group">
          <button id="prev-wrap-toggle" class="tool-btn ${wrapped ? "is-on" : ""}" title="Toggle line wrap">Wrap</button>
          <button id="prev-copy-btn" class="tool-btn" title="Copy file contents">Copy</button>
          <button id="prev-open-with" class="tool-btn ok" title="Open With… menu (r)">Open With (r)</button>
          <button id="prev-edit-pop" class="tool-btn accent">Edit in nvim (e)</button>
        </div>
      </div>
      <div class="preview-body">
        ${outlineChips ? `<div class="outline-bar">${outlineChips}</div>` : ""}
        ${codeHtml}
      </div>
    `;
    document.getElementById("prev-open-with")?.addEventListener("click", () => openWithModal(data.path));
    document.getElementById("prev-edit-pop")?.addEventListener("click", () => openExternal(data.path, "editor"));
    document.getElementById("prev-wrap-toggle")?.addEventListener("click", () => {
      state.codeWrap = !wrapped;
      renderMillerPreview(pane, data);
    });
    document.getElementById("prev-copy-btn")?.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(data.text || "");
        showToast(`Copied ${data.name}`, { variant: "ok", ttl: 1800 });
      } catch {
        showToast("Clipboard unavailable", { variant: "err", ttl: 2000 });
      }
    });
    pane.querySelectorAll(".outline-jump").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lineEl = pane.querySelector(`.code-line[data-line="${btn.dataset.line}"]`);
        if (!lineEl) return;
        pane.querySelectorAll(".code-line.is-flash").forEach((x) => x.classList.remove("is-flash"));
        lineEl.scrollIntoView({ behavior: "smooth", block: "center" });
        lineEl.classList.add("is-flash");
      });
    });
    pane.querySelector(".code-table")?.addEventListener("click", (ev) => {
      const ln = ev.target.closest(".code-ln");
      if (!ln) return;
      const lineEl = ln.closest(".code-line");
      if (!lineEl) return;
      const wasActive = lineEl.classList.contains("is-flash");
      pane.querySelectorAll(".code-line.is-flash").forEach((x) => x.classList.remove("is-flash"));
      if (!wasActive) lineEl.classList.add("is-flash");
    });
    return;
  }

  if (data.kind === "directory") {
    const repo = data.inspect?.repo;
    const repoBanner = repo
      ? `<div class="cockpit-card" style="margin-bottom:10px;">
          <div class="card-top">
            <span class="card-title">${esc(repo.org)}/${esc(repo.name)}</span>
            <span class="pill accent">${esc(repo.archetype)}</span>
          </div>
          <div class="pill-row">
            ${repo.branch ? `<span class="pill">${esc(repo.branch)}</span>` : ""}
            <span class="pill ${repo.is_dirty ? "danger" : "ok"}">${repo.is_dirty ? `${repo.dirty_count} dirty` : "clean"}</span>
            <span class="pill">docs:${esc(repo.docs_status)}</span>
            ${repo.todo_count ? `<span class="pill">${repo.todo_count} todos</span>` : ""}
          </div>
          <div class="muted">${esc(repo.description || repo.last_commit_subject || "")}</div>
        </div>`
      : "";
    const entriesHtml = (data.entries || [])
      .slice(0, 80)
      .map(
        (e) => `<div class="miller-row dir-child" data-path="${esc(e.path)}" data-dir="${e.is_dir}">
          <div class="row-left">
            ${fileIcon(e)}
            <span class="${fileNameClass(e)}">${esc(e.name)}</span>
          </div>
          <span class="row-meta">${e.has_git ? '<span class="mini-git-tag">git</span>' : fmtBytes(e.size_bytes)}</span>
        </div>`
      )
      .join("");
    pane.innerHTML = `
      <div class="preview-header">
        <div class="preview-title-group">${fileIcon({ is_dir: true, has_git: Boolean(repo), name: data.name })}<strong>${esc(data.name)}/</strong> <span class="muted">${(data.entries || []).length} entries</span></div>
        <button id="prev-dash-btn" class="tool-btn accent">Dashboard (wd)</button>
      </div>
      <div class="preview-body">
        ${repoBanner}
        ${entriesHtml || '<div class="empty-box">Empty folder</div>'}
      </div>
    `;
    document.getElementById("prev-dash-btn")?.addEventListener("click", () => navigateTo(data.path, { mode: "dashboard" }));
    pane.querySelectorAll(".dir-child").forEach((el) => {
      el.addEventListener("dblclick", () => {
        if (el.dataset.dir === "true") navigateTo(el.dataset.path, { mode: "files" });
        else openExternal(el.dataset.path, "default");
      });
    });
    return;
  }

  pane.innerHTML = `
    <div class="preview-header"><strong>${esc(data.name)}</strong> <span class="muted">${fmtBytes(data.size_bytes)}</span></div>
    <div class="preview-body"><div class="empty-box">Binary file (${esc(data.file_kind || "other")})</div></div>
  `;
}

// ---- 3. Media Contact Sheet Gallery View ----
async function loadGalleryView() {
  const tab = activeTab();
  resetTileQueue();
  document.getElementById("gallery-kind").value = tab.galleryKind;
  document.getElementById("gallery-pattern").value = tab.galleryPattern || "";
  document.getElementById("btn-gallery-theme").textContent = `Theme: ${state.svgTheme}`;
  document.querySelectorAll("#gallery-presets .preset-btn").forEach((b) => {
    b.classList.toggle("is-active", b.dataset.preset === tab.galleryPreset);
  });

  const params = new URLSearchParams({
    path: tab.path,
    kind: tab.galleryKind,
    preset: tab.galleryPreset,
    limit: "400",
  });
  if (tab.galleryPattern) params.set("pattern", tab.galleryPattern);
  const [media, inspect] = await Promise.all([
    apiGet(`/api/media?${params.toString()}`),
    apiGet(`/api/inspect?path=${encodeURIComponent(tab.path)}`),
  ]);
  state.mediaData = media;
  renderChrome(inspect.context);
  renderGalleryGrid();
  setGalleryView(tab.galleryView === "single" ? "single" : "grid");
}

function getFilteredGalleryItems() {
  const tab = activeTab();
  let items = state.mediaData?.items || [];
  if (tab.filter) {
    const q = tab.filter.toLowerCase();
    items = items.filter((i) => i.rel_path.toLowerCase().includes(q));
  }
  return items;
}

function galleryColumnCount() {
  const grid = document.getElementById("gallery-grid");
  if (!grid || grid.hidden) return 1;
  const tiles = grid.querySelectorAll(".gallery-tile");
  if (tiles.length < 2) return 1;
  const firstTop = tiles[0].offsetTop;
  let cols = 0;
  for (const t of tiles) {
    if (t.offsetTop === firstTop) cols++;
    else break;
  }
  return Math.max(1, cols);
}

function syncGalleryTileMarks() {
  const tab = activeTab();
  const grid = document.getElementById("gallery-grid");
  if (!grid) return;
  const markedSet = new Set(tab.marked);
  const items = getFilteredGalleryItems();
  grid.querySelectorAll(".gallery-tile").forEach((tile, idx) => {
    const item = items[idx];
    if (item) tile.classList.toggle("is-marked", markedSet.has(item.path));
  });
}

function updateGallerySelection() {
  const tab = activeTab();
  const items = getFilteredGalleryItems();
  if (!items.length) return;
  tab.galleryIndex = clampIndex(tab.galleryIndex, items.length);

  const grid = document.getElementById("gallery-grid");
  if (grid) {
    const tiles = grid.querySelectorAll(".gallery-tile");
    tiles.forEach((t, idx) => t.classList.toggle("is-selected", idx === tab.galleryIndex));
    if (!grid.hidden) {
      tiles[tab.galleryIndex]?.scrollIntoView({ block: "nearest" });
    }
  }
  if (tab.galleryView === "single") {
    tab.galleryZoom = 1;
    renderGalleryStage();
  }
}

function setGalleryView(viewMode) {
  const tab = activeTab();
  const items = getFilteredGalleryItems();
  const wantSingle = viewMode === "single" && items.length > 0;
  tab.galleryView = wantSingle ? "single" : "grid";

  const grid = document.getElementById("gallery-grid");
  const stage = document.getElementById("gallery-stage");
  const btn = document.getElementById("btn-gallery-toggle");
  if (grid) grid.hidden = wantSingle;
  if (stage) stage.hidden = !wantSingle;
  if (btn) {
    btn.textContent = wantSingle ? "Grid (Enter)" : "Stage (Enter)";
    btn.classList.toggle("is-on", wantSingle);
  }

  if (wantSingle) {
    tab.galleryZoom = 1;
    renderGalleryStage();
  } else {
    stopEmbeddedMedia(stage);
    if (stage) stage.innerHTML = "";
    updateGallerySelection();
  }
}

function toggleGalleryView() {
  const tab = activeTab();
  setGalleryView(tab.galleryView === "single" ? "grid" : "single");
}

function setGalleryZoom(nextZoom) {
  const tab = activeTab();
  tab.galleryZoom = Math.max(0.25, Math.min(4, Math.round(nextZoom * 100) / 100));
  const wrap = document.querySelector("#gallery-stage .gallery-stage-zoom-wrap");
  if (wrap) wrap.style.setProperty("--stage-zoom", String(tab.galleryZoom));
  const lbl = document.getElementById("stage-zoom-val");
  if (lbl) lbl.textContent = `${Math.round(tab.galleryZoom * 100)}%`;
}

function openGalleryInSvxiv() {
  const tab = activeTab();
  if (tab.marked.length > 0) {
    openExternal(tab.marked[0], "svxiv", [...tab.marked]);
    return;
  }
  const items = getFilteredGalleryItems().filter(
    (i) => i.media_type === "svg" || i.media_type === "raster"
  );
  if (!items.length) {
    openExternal(tab.path, "svxiv", [tab.path]);
    return;
  }
  const curItem = getFilteredGalleryItems()[tab.galleryIndex];
  const curIdx = curItem ? items.findIndex((i) => i.path === curItem.path) : 0;
  const start = curIdx >= 0 ? curIdx : 0;
  const ordered = [...items.slice(start), ...items.slice(0, start)].map((i) => i.path);
  openExternal(ordered[0], "svxiv", ordered);
}

let galleryStageSeq = 0;
async function renderGalleryStage() {
  const seq = ++galleryStageSeq;
  const tab = activeTab();
  const stage = document.getElementById("gallery-stage");
  if (!stage) return;
  stopEmbeddedMedia(stage);

  const items = getFilteredGalleryItems();
  if (!items.length) {
    setGalleryView("grid");
    return;
  }
  tab.galleryIndex = clampIndex(tab.galleryIndex, items.length);
  const item = items[tab.galleryIndex];
  const isMarked = tab.marked.includes(item.path);
  const atFirst = tab.galleryIndex === 0;
  const atLast = tab.galleryIndex === items.length - 1;
  const zoomPct = Math.round((tab.galleryZoom || 1) * 100);

  stage.innerHTML = `
    <div class="gallery-stage-bar">
      <div class="gallery-stage-title">
        <span class="pill accent">${tab.galleryIndex + 1} / ${items.length}</span>
        ${fileIcon(item)}
        <span class="gallery-stage-path" title="${esc(item.path)}">${esc(item.rel_path)}</span>
        <span id="stage-meta-info" class="muted">${fmtBytes(item.size_bytes)}</span>
        ${isMarked ? '<span class="pill mark">★ Marked</span>' : ""}
      </div>
      <div class="toolbar-group">
        <button id="stage-prev" class="tool-btn" ${atFirst ? "disabled" : ""} title="Previous (h / k / ←)">← Prev</button>
        <button id="stage-next" class="tool-btn" ${atLast ? "disabled" : ""} title="Next (l / j / →)">Next →</button>
        <span class="sep"></span>
        <button id="stage-zoom-out" class="tool-btn" title="Zoom out (-)">−</button>
        <button id="stage-zoom-val" class="tool-btn" title="Reset zoom (0)">${zoomPct}%</button>
        <button id="stage-zoom-in" class="tool-btn" title="Zoom in (+)">+</button>
        <span id="stage-svg-controls" class="toolbar-group"></span>
        <span class="sep"></span>
        <button id="stage-mark-btn" class="tool-btn ${isMarked ? "accent" : ""}" title="Toggle mark (Space)">${isMarked ? "★ Unmark" : "☆ Mark"}</button>
        <button id="stage-files-btn" class="tool-btn" title="Reveal in 3-column Files">Files</button>
        <button id="stage-svxiv-btn" class="tool-btn" title="Open gallery in standalone svxiv (O)">svxiv</button>
        <button id="stage-grid-btn" class="tool-btn accent" title="Back to Contact Sheet (Enter / Esc)">Grid (Enter)</button>
      </div>
    </div>
    <div class="gallery-stage-canvas" id="stage-canvas">
      <button id="stage-edge-prev" class="gallery-stage-nav is-prev" ${atFirst ? "disabled" : ""} title="Previous (h / ←)">‹</button>
      <div class="gallery-stage-zoom-wrap" style="--stage-zoom:${tab.galleryZoom || 1}">
        <div class="empty-box">Loading ${esc(item.name)}...</div>
      </div>
      <button id="stage-edge-next" class="gallery-stage-nav is-next" ${atLast ? "disabled" : ""} title="Next (l / →)">›</button>
    </div>
  `;

  document.getElementById("stage-prev")?.addEventListener("click", () => moveSelection(-1));
  document.getElementById("stage-next")?.addEventListener("click", () => moveSelection(1));
  document.getElementById("stage-edge-prev")?.addEventListener("click", () => moveSelection(-1));
  document.getElementById("stage-edge-next")?.addEventListener("click", () => moveSelection(1));
  document.getElementById("stage-zoom-out")?.addEventListener("click", () => setGalleryZoom((tab.galleryZoom || 1) - 0.25));
  document.getElementById("stage-zoom-in")?.addEventListener("click", () => setGalleryZoom((tab.galleryZoom || 1) + 0.25));
  document.getElementById("stage-zoom-val")?.addEventListener("click", () => setGalleryZoom(1));
  document.getElementById("stage-mark-btn")?.addEventListener("click", () => {
    toggleMark(item.path);
    syncGalleryTileMarks();
    renderGalleryStage();
  });
  document.getElementById("stage-files-btn")?.addEventListener("click", () =>
    navigateTo(parentPath(item.path), { mode: "files", selectPath: item.path })
  );
  document.getElementById("stage-svxiv-btn")?.addEventListener("click", openGalleryInSvxiv);
  document.getElementById("stage-grid-btn")?.addEventListener("click", () => setGalleryView("grid"));

  const wrap = stage.querySelector(".gallery-stage-zoom-wrap");
  const canvas = document.getElementById("stage-canvas");
  canvas?.addEventListener("dblclick", (e) => {
    if (e.target.closest("button, input, video, audio")) return;
    setGalleryView("grid");
  });

  if (item.media_type === "raster") {
    const img = document.createElement("img");
    img.className = "gallery-stage-img";
    img.alt = item.name;
    img.onload = () => {
      if (seq !== galleryStageSeq) return;
      const metaEl = document.getElementById("stage-meta-info");
      if (metaEl) metaEl.textContent = `${img.naturalWidth} × ${img.naturalHeight} px · ${fmtBytes(item.size_bytes)}`;
    };
    img.onerror = () => {
      if (seq !== galleryStageSeq) return;
      wrap.innerHTML = '<div class="empty-box">Unable to load raster image</div>';
    };
    wrap.innerHTML = "";
    wrap.appendChild(img);
    img.src = `/api/raw?path=${encodeURIComponent(item.path)}`;
    return;
  }

  if (item.media_type === "svg") {
    try {
      let pData = svgPreviewCache.get(item.path);
      if (!pData) {
        pData = await apiGet(`/api/preview?path=${encodeURIComponent(item.path)}`);
        svgPreviewCache.set(item.path, pData);
      }
      if (seq !== galleryStageSeq) return;
      const vb = pData.meta?.viewbox ? pData.meta.viewbox.join(" ") : "auto";
      const metaEl = document.getElementById("stage-meta-info");
      if (metaEl) {
        metaEl.innerHTML = `<span class="pill accent">${esc(pData.profile || "svg")}</span> ${fmtBytes(pData.size_bytes)} · vb(${esc(vb)})`;
      }
      const svgCtrls = document.getElementById("stage-svg-controls");
      if (svgCtrls && pData.paired_url) {
        svgCtrls.innerHTML = `
          <button id="stage-fac-btn" class="tool-btn ${state.showFacsimile ? "is-on" : ""}" title="Toggle paired facsimile underlay (o)">Facsimile</button>
          <input id="stage-fac-opacity" class="gallery-stage-slider" type="range" min="0" max="1" step="0.05" value="${state.facsimileOpacity}" title="Facsimile opacity" />
        `;
        document.getElementById("stage-fac-btn")?.addEventListener("click", () => {
          state.showFacsimile = !state.showFacsimile;
          renderGalleryStage();
        });
        document.getElementById("stage-fac-opacity")?.addEventListener("input", (e) => {
          state.facsimileOpacity = Number(e.target.value);
          const under = wrap.querySelector(".facsimile-underlay");
          if (under) under.style.opacity = String(state.facsimileOpacity);
        });
      }
      wrap.innerHTML = `
        ${pData.paired_url && state.showFacsimile ? `<img class="facsimile-underlay" src="${esc(pData.paired_url)}" style="opacity:${state.facsimileOpacity}" alt="facsimile" />` : ""}
        <div id="gallery-stage-svg-host" class="svg-shadow-host"></div>
      `;
      await mountSvgIntoShadow(document.getElementById("gallery-stage-svg-host"), pData);
    } catch (err) {
      if (seq !== galleryStageSeq) return;
      wrap.innerHTML = `<div class="empty-box">SVG preview failed: ${esc(err.message)}</div>`;
    }
    return;
  }

  if (item.media_type === "video" || item.media_type === "audio") {
    const tag = item.media_type === "video" ? "video" : "audio";
    const rawUrl = `/api/raw?path=${encodeURIComponent(item.path)}`;
    wrap.innerHTML = `<${tag} class="gallery-stage-media" controls src="${esc(rawUrl)}"></${tag}>`;
    return;
  }

  if (item.path.toLowerCase().endsWith(".pdf")) {
    const rawUrl = `/api/raw?path=${encodeURIComponent(item.path)}`;
    wrap.innerHTML = `<iframe class="gallery-stage-pdf" src="${esc(rawUrl)}" title="${esc(item.name)}"></iframe>`;
    return;
  }

  wrap.innerHTML = `<div class="empty-box">${esc(item.rel_path)} (${esc(item.media_type)}) — press <kbd>e</kbd> to edit or click Files</div>`;
}

function renderGalleryGrid() {
  const tab = activeTab();
  const grid = document.getElementById("gallery-grid");
  grid.innerHTML = "";
  resetTileQueue();

  const items = getFilteredGalleryItems();
  document.getElementById("gallery-stats").textContent = `${items.length} / ${state.mediaData?.total_matched ?? items.length} items`;

  if (items.length === 0) {
    grid.innerHTML = '<div class="empty-box" style="grid-column:1/-1;">No matching media assets in this subtree.</div>';
    return;
  }

  const markedSet = new Set(tab.marked);
  tab.galleryIndex = Math.max(0, Math.min(tab.galleryIndex, items.length - 1));

  items.forEach((item, idx) => {
    const tile = document.createElement("div");
    tile.className = `gallery-tile ${idx === tab.galleryIndex ? "is-selected" : ""} ${markedSet.has(item.path) ? "is-marked" : ""}`;
    tile.title = item.rel_path;

    const previewBox = document.createElement("div");
    previewBox.className = "gallery-tile-preview";
    previewBox.innerHTML = '<span class="muted">...</span>';

    const caption = document.createElement("div");
    caption.className = "gallery-tile-caption";
    caption.textContent = item.rel_path;

    tile.append(previewBox, caption);
    tile.addEventListener("click", (e) => {
      if (e.shiftKey || e.ctrlKey) {
        toggleMark(item.path);
        tile.classList.toggle("is-marked", tab.marked.includes(item.path));
      } else {
        tab.galleryIndex = idx;
        grid.querySelectorAll(".gallery-tile.is-selected").forEach((x) => x.classList.remove("is-selected"));
        tile.classList.add("is-selected");
      }
    });
    tile.addEventListener("dblclick", () => {
      tab.galleryIndex = idx;
      setGalleryView("single");
    });
    grid.appendChild(tile);

    // Queue actual media render (eager <img>, never detached loading="lazy")
    if (item.media_type === "raster") {
      enqueueTileLoad(
        () =>
          new Promise((resolve) => {
            const img = document.createElement("img");
            img.alt = item.name;
            img.onload = () => resolve();
            img.onerror = () => {
              previewBox.innerHTML = '<span class="muted">ERR</span>';
              resolve();
            };
            previewBox.innerHTML = "";
            previewBox.appendChild(img);
            img.src = `/api/raw?path=${encodeURIComponent(item.path)}`;
          })
      );
    } else if (item.media_type === "svg") {
      enqueueTileLoad(async () => {
        try {
          let pData = svgPreviewCache.get(item.path);
          if (!pData) {
            pData = await apiGet(`/api/preview?path=${encodeURIComponent(item.path)}`);
            svgPreviewCache.set(item.path, pData);
          }
          previewBox.innerHTML = "";
          const host = document.createElement("div");
          host.className = "svg-shadow-host";
          previewBox.appendChild(host);
          await mountSvgIntoShadow(host, pData);
        } catch {
          previewBox.innerHTML = '<span class="muted">SVG ERR</span>';
        }
      });
    } else {
      previewBox.innerHTML = `<span class="pill">${esc(item.media_type)}</span>`;
    }
  });
}

// ---- 4. Git View ----
async function loadGitView() {
  const tab = activeTab();
  const [inspect, diffRes, branchRes] = await Promise.all([
    apiGet(`/api/inspect?path=${encodeURIComponent(tab.path)}`),
    apiPost("/api/actions/run", { path: tab.path, action_id: "git.status_diff", params: {} }).catch(() => null),
    apiPost("/api/actions/run", { path: tab.path, action_id: "git.branches", params: {} }).catch(() => null),
  ]);
  renderChrome(inspect.context);
  const view = document.getElementById("git-view");

  if (!diffRes || !diffRes.ok) {
    view.innerHTML = `
      <div class="empty-box">
        Git inspection is available inside a git repository (current level: <strong>${esc(inspect.context.level)}</strong>).
      </div>
    `;
    return;
  }

  const colorizedDiff = (diffRes.stdout || "(working tree clean)")
    .split("\n")
    .map((line) => {
      if (line.startsWith("+") && !line.startsWith("+++")) return `<span class="diff-add">${esc(line)}</span>`;
      if (line.startsWith("-") && !line.startsWith("---")) return `<span class="diff-del">${esc(line)}</span>`;
      if (line.startsWith("@@") || line.startsWith("diff ")) return `<span class="diff-hunk">${esc(line)}</span>`;
      return esc(line);
    })
    .join("\n");

  view.innerHTML = `
    <div class="dash-header">
      <div>
        <h1 class="dash-title">Git Status &amp; Diff — ${esc(basename(inspect.context.project_root || tab.path))}</h1>
        <p class="dash-subtitle">${esc(diffRes.summary || "")}</p>
      </div>
      <div class="toolbar-group">
        <button id="git-rollup-btn" class="pill-btn accent">Rollup Readiness Check</button>
        <button id="git-large-btn" class="pill-btn">Scan Large Files</button>
      </div>
    </div>
    ${branchRes?.stdout ? `<div class="section-heading"><span>Branches</span></div><pre class="diff-block">${esc(branchRes.stdout)}</pre>` : ""}
    <div class="section-heading"><span>Status &amp; Working Diff</span></div>
    <pre class="diff-block">${colorizedDiff}</pre>
  `;

  document.getElementById("git-rollup-btn")?.addEventListener("click", () => runRegisteredAction("curate.rollup_check"));
  document.getElementById("git-large-btn")?.addEventListener("click", () => runRegisteredAction("git.large_files"));
}

// ---- 5. Todos View ----
async function loadTodosView() {
  const tab = activeTab();
  const [inspect, todos] = await Promise.all([
    apiGet(`/api/inspect?path=${encodeURIComponent(tab.path)}`),
    apiGet(`/api/todos?path=${encodeURIComponent(tab.path)}`),
  ]);
  state.todosData = todos;
  renderChrome(inspect.context);
  renderTodosList();
}

function renderTodosList() {
  const tab = activeTab();
  const view = document.getElementById("todos-view");
  let items = state.todosData?.items || [];
  if (tab.filter) {
    const q = tab.filter.toLowerCase();
    items = items.filter(
      (t) =>
        (t.project || "").toLowerCase().includes(q) ||
        (t.filename || "").toLowerCase().includes(q) ||
        (t.summary || "").toLowerCase().includes(q)
    );
  }
  view.innerHTML = `
    <div class="dash-header">
      <div>
        <h1 class="dash-title">Ordered Todos (${items.length})</h1>
        <p class="dash-subtitle">Scope: ${esc(state.todosData?.root || tab.path)}</p>
      </div>
    </div>
    ${
      items.length === 0
        ? '<div class="empty-box">No todo files found in this scope.</div>'
        : items
            .map(
              (t) => `
          <div class="todo-item" data-path="${esc(t.filepath || "")}">
            <div>
              <div><span class="pill accent">#${esc(t.order)}</span> <strong>${esc(t.project)}</strong> / ${esc(t.filename)}</div>
              <div class="muted" style="margin-top:4px;">${esc(t.summary || "")}</div>
            </div>
            <button class="tool-btn todo-edit" data-path="${esc(t.filepath || "")}">nvim</button>
          </div>`
            )
            .join("")
    }
  `;
  view.querySelectorAll(".todo-item").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (e.target.classList.contains("todo-edit")) {
        openExternal(e.target.dataset.path, "editor");
      } else if (el.dataset.path) {
        navigateTo(parentPath(el.dataset.path), { mode: "files", selectPath: el.dataset.path });
      }
    });
  });
}

// ---- Actions, Filesystem, Focus & External Launchers ----
function toggleMark(path) {
  const tab = activeTab();
  const idx = tab.marked.indexOf(path);
  if (idx >= 0) tab.marked.splice(idx, 1);
  else tab.marked.push(path);
  renderChrome(state.inspectData?.context || state.listData?.context);
}

function getSelectedPathsForOp() {
  const tab = activeTab();
  if (tab.marked.length > 0) return [...tab.marked];
  if (tab.mode === "files") {
    const items = getFilteredMillerItems();
    const cur = items[tab.selectedIndex];
    if (cur) return [cur.path];
  } else if (tab.mode === "gallery") {
    const items = getFilteredGalleryItems();
    const cur = items[tab.galleryIndex];
    if (cur) return [cur.path];
  }
  return [tab.path];
}

async function runRegisteredAction(actionId, params = {}, dryRun = false) {
  const tab = activeTab();
  document.getElementById("status-info").textContent = `Running ${actionId}...`;
  try {
    const res = await apiPost("/api/actions/run", {
      path: tab.path,
      action_id: actionId,
      params,
      dry_run: dryRun,
    });
    showConsoleOutput(res);
    showToast(`${actionId}: ${res.ok ? "ok" : "failed"}`, { variant: res.ok ? "ok" : "err" });
    document.getElementById("status-info").textContent = `${actionId} done`;
  } catch (err) {
    showToast(`Action error: ${err.message}`, { variant: "err" });
  }
}

function isPhotonApp() {
  return Boolean(window.webkit?.messageHandlers?.photonApp);
}

async function launchRepoSite(repoPath, { target = null, subpath = "", relUrl = null } = {}) {
  const effectiveTarget = target || (isPhotonApp() ? "app" : "tab");
  if (effectiveTarget === "tab" && relUrl) {
    window.open(relUrl, "_blank", "noopener");
    showToast("Opened website in new tab", { variant: "ok", ttl: 2000 });
    return;
  }
  try {
    const apiTarget = effectiveTarget === "tab" ? "url" : effectiveTarget;
    const res = await apiPost("/api/site/launch", {
      path: repoPath,
      target: apiTarget,
      subpath: subpath || "",
    });
    if (!res.ok) {
      showToast(res.error || "Unable to open website", { variant: "err" });
      return;
    }
    if (effectiveTarget === "tab" && res.rel_url) {
      window.open(res.rel_url, "_blank", "noopener");
      showToast("Opened website in new tab", { variant: "ok", ttl: 2000 });
      return;
    }
    showToast(
      apiTarget === "browser" ? `Opened website in browser` : `Opened site window`,
      { variant: "ok", ttl: 2500 }
    );
  } catch (err) {
    showToast(`Site launch failed: ${err.message}`, { variant: "err" });
  }
}

async function launchRepoFolio(repoPath, { target = null } = {}) {
  const effectiveTarget = target || (isPhotonApp() ? "app" : "tab");
  const statusEl = document.getElementById("status-info");
  if (statusEl) statusEl.textContent = "Starting Folio Review...";
  try {
    const apiTarget = effectiveTarget === "tab" ? "url" : effectiveTarget;
    const res = await apiPost("/api/folio/launch", {
      path: repoPath,
      target: apiTarget,
    });
    if (!res.ok) {
      showToast(res.error || "Folio Review failed to start", { variant: "err", ttl: 6000 });
      if (statusEl) statusEl.textContent = "Folio launch failed";
      return;
    }
    if (effectiveTarget === "tab" && res.url) {
      window.open(res.url, "_blank", "noopener");
    }
    const suffix = res.reused ? " (reused)" : "";
    showToast(`Folio Review live at :${res.port}${suffix}`, { variant: "ok", ttl: 3000 });
    if (statusEl) statusEl.textContent = `Folio :${res.port} ready`;
    if (activeTab().mode === "dashboard") loadCurrentView();
  } catch (err) {
    showToast(`Folio launch failed: ${err.message}`, { variant: "err" });
    if (statusEl) statusEl.textContent = "Folio error";
  }
}

async function stopRepoFolio({ path = null, port = null } = {}) {
  try {
    const res = await apiPost("/api/folio/stop", { path, port });
    if (!res.ok) {
      showToast(res.error || "Could not stop Folio server", { variant: "err" });
      return;
    }
    showToast(`Stopped Folio Review :${res.session?.port ?? port ?? ""}`, { variant: "ok", ttl: 2500 });
    if (activeTab().mode === "dashboard") loadCurrentView();
  } catch (err) {
    showToast(`Stop Folio failed: ${err.message}`, { variant: "err" });
  }
}

async function openExternal(path, mode = "default", paths = []) {
  try {
    const res = await apiPost("/api/open", { path, mode, paths });
    if (!res.ok) showToast(res.error || "Launch failed", { variant: "err" });
    else showToast(`Opened with ${res.mode}`, { variant: "ok", ttl: 2000 });
  } catch (err) {
    showToast(`Open failed: ${err.message}`, { variant: "err" });
  }
}

async function setClipboard(mode) {
  const paths = getSelectedPathsForOp();
  if (!paths.length) return;
  const res = await apiPost("/api/clipboard", { mode, paths });
  state.clipboard = res;
  updateClipboardIndicator();
  if (activeTab().mode === "files") renderMillerColumns();
  showToast(`${mode === "cut" ? "Cut" : "Yanked"} ${paths.length} item(s)`, { ttl: 2000 });
}

async function pasteClipboard() {
  if (state.clipboard.mode === "clear" || !state.clipboard.paths.length) {
    showToast("Clipboard is empty", { ttl: 2000 });
    return;
  }
  const destDir = activeTab().path;
  const endpoint = state.clipboard.mode === "cut" ? "/api/fs/move" : "/api/fs/copy";
  const res = await apiPost(endpoint, { sources: state.clipboard.paths, dest_dir: destDir });
  showToast(res.message || (res.ok ? "Pasted" : "Paste failed"), { variant: res.ok ? "ok" : "err" });
  if (res.ok && state.clipboard.mode === "cut") {
    state.clipboard = await apiPost("/api/clipboard", { mode: "clear", paths: [] });
    updateClipboardIndicator();
  }
  loadCurrentView();
}

function openInputModal({ title, desc = "", value = "", placeholder = "", extraHtml = "", onConfirm }) {
  state.modalOpen = "input";
  state.inputConfirmFn = onConfirm;
  document.getElementById("input-modal-title").textContent = title;
  document.getElementById("input-modal-desc").textContent = desc;
  document.getElementById("input-modal-extra").innerHTML = extraHtml;
  const field = document.getElementById("input-modal-field");
  field.hidden = placeholder === null;
  field.value = value;
  field.placeholder = placeholder || "";
  document.getElementById("input-modal").hidden = false;
  if (!field.hidden) {
    field.focus();
    field.select();
  }
}

function closeAllModals() {
  state.modalOpen = null;
  state.inputConfirmFn = null;
  ["palette-modal", "jump-modal", "open-with-modal", "input-modal", "help-modal"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.hidden = true;
  });
}

function promptRename() {
  const paths = getSelectedPathsForOp();
  const src = paths[0];
  if (!src) return;
  openInputModal({
    title: "Rename",
    desc: src,
    value: basename(src),
    placeholder: "New name...",
    onConfirm: async (newName) => {
      if (!newName.trim()) return;
      const res = await apiPost("/api/fs/rename", { src, new_name: newName.trim() });
      showToast(res.message || "Renamed", { variant: res.ok ? "ok" : "err" });
      loadCurrentView();
    },
  });
}

function promptCreate() {
  const parent = activeTab().path;
  openInputModal({
    title: "New Folder or File",
    desc: `Inside ${parent}`,
    value: "",
    placeholder: "Name (append / for folder, otherwise file)...",
    onConfirm: async (raw) => {
      const name = raw.trim();
      if (!name) return;
      const isDir = name.endsWith("/");
      const clean = isDir ? name.slice(0, -1) : name;
      const endpoint = isDir ? "/api/fs/mkdir" : "/api/fs/touch";
      const res = await apiPost(endpoint, { parent, name: clean });
      showToast(res.message || "Created", { variant: res.ok ? "ok" : "err" });
      loadCurrentView();
    },
  });
}

function promptTrash() {
  const paths = getSelectedPathsForOp();
  if (!paths.length) return;
  openInputModal({
    title: `Send ${paths.length} item(s) to Desktop Trash?`,
    desc: paths.slice(0, 6).join("\n") + (paths.length > 6 ? `\n... +${paths.length - 6} more` : ""),
    placeholder: null,
    onConfirm: async () => {
      const res = await apiPost("/api/fs/trash", { paths });
      activeTab().marked = [];
      showToast(res.message || "Trashed", { variant: res.ok ? "ok" : "err" });
      loadCurrentView();
    },
  });
}

function promptPinFocus() {
  const tab = activeTab();
  const selected = tab.marked.length ? [...tab.marked] : getSelectedPathsForOp();
  openInputModal({
    title: "Pin to Shared Human-AI Focus",
    desc: `Path: ${tab.path} (${selected.length} selected)`,
    value: "",
    placeholder: "Optional handoff note for AI / clerk mcp...",
    onConfirm: async (note) => {
      const res = await apiPost("/api/focus", {
        path: tab.path,
        selected_paths: selected,
        note: note.trim() || null,
        slot: "default",
        source: "ui",
      });
      state.focusSlots[res.slot] = res;
      updateFocusPill();
      showToast(`Pinned focus[${res.slot}] -> ${basename(res.path)}`, { variant: "ok" });
    },
  });
}

// ---- Command Palette Modal ----
async function openPalette() {
  state.modalOpen = "palette";
  const tab = activeTab();
  document.getElementById("palette-modal").hidden = false;
  const input = document.getElementById("palette-input");
  input.value = "";
  document.getElementById("palette-params").value = "";
  input.focus();

  const data = await apiGet(`/api/actions?path=${encodeURIComponent(tab.path)}&include_interactive=true`);
  state.paletteActions = data.actions || [];
  state.paletteIndex = 0;
  renderPaletteList();
}

function getFilteredPalette() {
  const q = document.getElementById("palette-input").value.trim().toLowerCase();
  if (!q) return state.paletteActions;
  return state.paletteActions.filter(
    (a) =>
      a.id.toLowerCase().includes(q) ||
      a.title.toLowerCase().includes(q) ||
      a.category.toLowerCase().includes(q) ||
      (a.description || "").toLowerCase().includes(q)
  );
}

function renderPaletteList() {
  const list = document.getElementById("palette-list");
  const items = getFilteredPalette();
  state.paletteIndex = Math.min(state.paletteIndex, Math.max(0, items.length - 1));
  list.innerHTML = "";

  if (items.length === 0) {
    list.innerHTML = '<div class="empty-box">No actions match for this context.</div>';
    return;
  }

  items.forEach((a, idx) => {
    const row = document.createElement("div");
    row.className = `palette-row ${idx === state.paletteIndex ? "is-selected" : ""}`;
    row.innerHTML = `
      <div>
        <div class="palette-row-title">${esc(a.title)} <span class="muted">(${esc(a.id)})</span></div>
        <div class="palette-row-desc">${esc(a.description || "")}</div>
      </div>
      <span class="pill">${esc(a.category)}</span>
    `;
    row.addEventListener("click", () => executePaletteSelection(a));
    list.appendChild(row);
  });
}

async function executePaletteSelection(action) {
  if (!action) return;
  const dryRun = document.getElementById("palette-dry-run").checked;
  const rawParams = document.getElementById("palette-params").value.trim();
  let params = {};
  if (rawParams) {
    try {
      params = JSON.parse(rawParams);
    } catch {
      showToast("Invalid JSON in params field", { variant: "err" });
      return;
    }
  }
  closeAllModals();
  await runRegisteredAction(action.id, params, dryRun);
}

// ---- Quick-Jump Bookmarks & Focus Modal ----
async function openJumpModal() {
  state.modalOpen = "jump";
  const focusResp = await apiGet("/api/focus").catch(() => ({ slots: {} }));
  state.focusSlots = focusResp.slots || {};
  updateFocusPill();

  const body = document.getElementById("jump-body");
  body.innerHTML = "";

  Object.entries(state.focusSlots).forEach(([slot, entry]) => {
    const btn = document.createElement("button");
    btn.className = "jump-btn";
    btn.innerHTML = `
      <div>
        <div><span class="pill accent">focus:${esc(slot)}</span> <strong>${esc(basename(entry.path))}</strong></div>
        <div class="muted">${esc(entry.note || entry.path)}</div>
      </div>
      <span class="pill info">${esc(entry.source)}</span>
    `;
    btn.addEventListener("click", () => {
      closeAllModals();
      navigateTo(entry.path, { mode: "files" });
    });
    body.appendChild(btn);
  });

  Object.entries(state.bookmarks || {}).forEach(([key, path]) => {
    const btn = document.createElement("button");
    btn.className = "jump-btn";
    btn.innerHTML = `
      <div>
        <div><kbd>g${esc(key)}</kbd> <strong>${esc(basename(path))}</strong></div>
        <div class="muted">${esc(path)}</div>
      </div>
    `;
    btn.addEventListener("click", () => {
      closeAllModals();
      navigateTo(path, { mode: "dashboard" });
    });
    body.appendChild(btn);
  });

  // Always offer System Root (/) quick jump in Jump Modal
  if (!Object.values(state.bookmarks || {}).includes("/")) {
    const rootJump = document.createElement("button");
    rootJump.className = "jump-btn";
    rootJump.innerHTML = `
      <div>
        <div><span class="pill accent">root</span> <strong>System Root (/)</strong></div>
        <div class="muted">Disk mounts, host vitals &amp; system updates</div>
      </div>
    `;
    rootJump.addEventListener("click", () => {
      closeAllModals();
      navigateTo("/", { mode: "dashboard" });
    });
    body.appendChild(rootJump);
  }

  document.getElementById("jump-modal").hidden = false;
}

// ---- Ranger-Style Open With Modal (r) ----
async function openWithModal(targetPath, paths = []) {
  const target = targetPath || activeTab().path;
  if (!target) return;
  try {
    const resp = await apiGet(`/api/open/options?path=${encodeURIComponent(target)}`);
    state.modalOpen = "open_with";
    state.openWithTarget = resp.path || target;
    state.openWithOptions = resp.options || [];
    state.openWithIndex = 0;
    state.openWithPaths = paths.length ? paths : [state.openWithTarget];

    document.getElementById("open-with-target").textContent = `${resp.name || basename(target)} — ${state.openWithTarget}`;
    const customIn = document.getElementById("open-with-custom");
    if (customIn) customIn.value = "";
    renderOpenWithList();
    document.getElementById("open-with-modal").hidden = false;
    // Blur any active element so immediate 0-9 / j / k / Enter picks work like Ranger
    if (document.activeElement && document.activeElement !== document.body) {
      document.activeElement.blur();
    }
  } catch (err) {
    showToast(`Open With failed: ${err.message}`, { variant: "err" });
  }
}

function renderOpenWithList() {
  const list = document.getElementById("open-with-list");
  if (!list) return;
  const opts = state.openWithOptions || [];
  if (!opts.length) {
    list.innerHTML = '<div class="empty-box">No openers available — enter a custom command below.</div>';
    return;
  }
  state.openWithIndex = clampIndex(state.openWithIndex, opts.length);
  list.innerHTML = opts
    .map(
      (opt, idx) => `
      <div class="open-with-row ${idx === state.openWithIndex ? "is-selected" : ""}" data-idx="${idx}">
        <div class="open-with-row-left">
          <kbd class="ow-num">${idx < 10 ? idx : "·"}</kbd>
          <span class="ow-label">${esc(opt.label)}</span>
          <span class="pill ${opt.category === "web" ? "ok" : opt.category === "edit" ? "accent" : "info"}">${esc(opt.category || "open")}</span>
        </div>
        <span class="ow-detail muted" title="${esc(opt.detail || "")}">${esc(opt.detail || "")}</span>
      </div>`
    )
    .join("");

  list.querySelectorAll(".open-with-row").forEach((row) => {
    row.addEventListener("mouseenter", () => {
      state.openWithIndex = Number(row.dataset.idx);
      list.querySelectorAll(".open-with-row").forEach((r, i) =>
        r.classList.toggle("is-selected", i === state.openWithIndex)
      );
    });
    row.addEventListener("click", () => {
      const idx = Number(row.dataset.idx);
      executeOpenWithOption(opts[idx]);
    });
  });
  list.querySelector(".open-with-row.is-selected")?.scrollIntoView({ block: "nearest" });
}

async function executeOpenWithOption(opt) {
  if (!opt) return;
  const target = state.openWithTarget;
  const paths = state.openWithPaths;
  closeAllModals();

  // If browsing Clerk in a regular web browser and user picks site_browser, open direct tab
  if (opt.id === "site_browser" && opt.rel_url && !isPhotonApp()) {
    window.open(opt.rel_url, "_blank", "noopener");
    showToast(`Opened ${opt.rel_url} in new tab`, { variant: "ok", ttl: 2000 });
    return;
  }

  try {
    const res = await apiPost("/api/open", {
      path: target,
      option_id: opt.id,
      paths: opt.id === "svxiv" || opt.id === "mpv" ? paths : [],
    });
    if (!res.ok) showToast(res.error || "Launch failed", { variant: "err" });
    else showToast(`Opened with ${opt.label}`, { variant: "ok", ttl: 2200 });
  } catch (err) {
    showToast(`Open failed: ${err.message}`, { variant: "err" });
  }
}

async function executeOpenWithCustom(cmdStr) {
  const trimmed = (cmdStr || "").trim();
  if (!trimmed) return;
  const target = state.openWithTarget;
  closeAllModals();
  try {
    const res = await apiPost("/api/open", {
      path: target,
      custom_cmd: trimmed,
    });
    if (!res.ok) showToast(res.error || "Command failed", { variant: "err" });
    else showToast(`Launched: ${trimmed}`, { variant: "ok", ttl: 2200 });
  } catch (err) {
    showToast(`Open failed: ${err.message}`, { variant: "err" });
  }
}

// ---- Theme Cycling ----
function cycleSvgTheme() {
  const idx = SVG_THEMES.indexOf(state.svgTheme);
  state.svgTheme = SVG_THEMES[(idx + 1) % SVG_THEMES.length];
  document.body.dataset.svgTheme = state.svgTheme;
  saveTabs();
  const btn = document.getElementById("btn-gallery-theme");
  if (btn) btn.textContent = `Theme: ${state.svgTheme}`;
  const tab = activeTab();
  if (tab.mode === "files" && state.previewData?.kind === "svg") {
    renderMillerPreview(document.getElementById("col-preview"), state.previewData);
  } else if (tab.mode === "gallery") {
    if (tab.galleryView === "single") renderGalleryStage();
    else renderGalleryGrid();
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
  es.onerror = () => {
    dot.className = "sse-dot is-err";
    dot.title = "SSE reconnecting...";
  };
}

// ---- Keyboard Dispatcher (Ranger-Aligned + Clerk Leader Chords) ----
const CHORD_HINTS = {
  w: "w → d:Dashboard · f:Files · i:Gallery · g:Git · t:Todos · w:Website · v:Folio · n:New Window",
  g: "g → g:Top · n:New Tab · t/T:Tab · c:Close · h:~ · p:PROJECTS · /:Root · .:.photon · G/P/H/W/A:Orgs",
  y: "y → y:Copy · p:Copy Path · d:Copy Dir · n:Copy Name",
  d: "d → d:Cut · D:Trash",
  p: "p → p:Paste",
  u: "u → v:Unmark All · d/y:Clear Clipboard · q:Restore Tab",
  c: "c → w:Rename",
  m: "m → k:New Folder/File",
  z: "z → h:Hidden · _:Flatten · 0:Unflatten · z:Toggle Flatten",
};

function clearChord() {
  if (state.chordTimer) {
    clearTimeout(state.chordTimer);
    state.chordTimer = null;
  }
  state.pendingChord = "";
  const el = document.getElementById("status-chord");
  if (el) {
    el.hidden = true;
    el.textContent = "";
  }
}

function startChord(prefix) {
  clearChord();
  state.pendingChord = prefix;
  const el = document.getElementById("status-chord");
  if (el) {
    el.textContent = CHORD_HINTS[prefix] || `${prefix}…`;
    el.hidden = false;
  }
  state.chordTimer = setTimeout(() => {
    clearChord();
  }, 3200);
}

async function copyTextToClipboard(text, label) {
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

function spawnNewClerkWindow() {
  const curUrl = `${window.location.origin}/#path=${encodeURIComponent(activeTab().path)}`;
  if (!postNativeBridge({ action: "new_window", url: curUrl })) {
    window.open(curUrl, "_blank");
  }
}

function activeRepoPathForLaunch() {
  return (
    state.inspectData?.repo?.path ||
    state.listData?.context?.project_root ||
    activeTab().path
  );
}

function launchActiveRepoSite({ alternate = false } = {}) {
  const repoPath = activeRepoPathForLaunch();
  const relUrl = state.inspectData?.site?.url || null;
  const target = alternate ? (isPhotonApp() ? "browser" : "app") : null;
  launchRepoSite(repoPath, { target, relUrl });
}

function launchActiveRepoFolio({ alternate = false } = {}) {
  const repoPath = activeRepoPathForLaunch();
  const target = alternate ? (isPhotonApp() ? "browser" : "app") : null;
  launchRepoFolio(repoPath, { target });
}

function toggleHiddenFiles() {
  const tab = activeTab();
  if (tab.mode !== "files") return;
  tab.showHidden = !tab.showHidden;
  saveTabs();
  loadMillerView();
  showToast(tab.showHidden ? "Hidden files: shown" : "Hidden files: hidden", { ttl: 1500 });
}

function setFlattenMode(val) {
  const tab = activeTab();
  if (tab.mode !== "files") return;
  tab.flatten = Boolean(val);
  loadMillerView();
  showToast(tab.flatten ? "Flatten: ON" : "Flatten: OFF", { ttl: 1500 });
}

async function clearFileClipboard() {
  state.clipboard = await apiPost("/api/clipboard", { mode: "clear", paths: [] });
  updateClipboardIndicator();
  if (activeTab().mode === "files") renderMillerColumns();
  showToast("Cleared file clipboard", { ttl: 1600 });
}

function invertAllMarks() {
  const tab = activeTab();
  let paths = [];
  if (tab.mode === "files") {
    paths = getFilteredMillerItems().map((i) => i.path);
  } else if (tab.mode === "gallery") {
    paths = getFilteredGalleryItems().map((i) => i.path);
  } else {
    return;
  }
  const cur = new Set(tab.marked);
  tab.marked = paths.filter((p) => !cur.has(p));
  if (tab.mode === "files") renderMillerColumns();
  else if (tab.mode === "gallery") renderGalleryGrid();
  renderChrome(state.inspectData?.context || state.listData?.context);
}

function clearAllMarks() {
  const tab = activeTab();
  tab.marked = [];
  if (tab.mode === "files") renderMillerColumns();
  else if (tab.mode === "gallery") renderGalleryGrid();
  renderChrome(state.inspectData?.context || state.listData?.context);
  showToast("Cleared marks", { ttl: 1400 });
}

function openFilterBar() {
  const tab = activeTab();
  const fbar = document.getElementById("filter-bar");
  fbar.hidden = false;
  const fin = document.getElementById("filter-input");
  fin.value = tab.filter;
  fin.focus();
  fin.select();
}

function handleChordSecondKey(prefix, e) {
  const tab = activeTab();
  clearChord();
  e.preventDefault();

  if (prefix === "w") {
    if (e.key === "d") setMode("dashboard");
    else if (e.key === "f") setMode("files");
    else if (e.key === "i") setMode("gallery");
    else if (e.key === "g") setMode("git");
    else if (e.key === "t") setMode("todos");
    else if (e.key === "w") launchActiveRepoSite({ alternate: false });
    else if (e.key === "W") launchActiveRepoSite({ alternate: true });
    else if (e.key === "v") launchActiveRepoFolio({ alternate: false });
    else if (e.key === "V") launchActiveRepoFolio({ alternate: true });
    else if (e.key === "n") spawnNewClerkWindow();
    else showToast(`Unknown window chord: w${e.key}`, { ttl: 1500 });
    return;
  }

  if (prefix === "g") {
    if (e.key === "g") jumpSelection("top");
    else if (e.key === "n") addNewTab();
    else if (e.key === "t") cycleTab(1);
    else if (e.key === "T") cycleTab(-1);
    else if (e.key === "c") closeTab(tab.id);
    else if (state.bookmarks[e.key]) {
      const targetMode = tab.mode === "files" ? "files" : "dashboard";
      navigateTo(state.bookmarks[e.key], { mode: targetMode });
    } else {
      showToast(`No bookmark g${e.key} (press \` for all bookmarks)`, { ttl: 1800 });
    }
    return;
  }

  if (prefix === "y") {
    if (e.key === "y") {
      if (tab.mode === "files") setClipboard("copy");
    } else if (e.key === "p") {
      const target = getSelectedPathsForOp()[0] || tab.path;
      copyTextToClipboard(target, "path");
    } else if (e.key === "d") {
      copyTextToClipboard(tab.path, "dir");
    } else if (e.key === "n") {
      const target = getSelectedPathsForOp()[0] || tab.path;
      copyTextToClipboard(basename(target), "name");
    }
    return;
  }

  if (prefix === "d") {
    if (e.key === "d" && tab.mode === "files") setClipboard("cut");
    else if (e.key === "D" && tab.mode === "files") promptTrash();
    return;
  }

  if (prefix === "p") {
    if (e.key === "p" && tab.mode === "files") pasteClipboard();
    return;
  }

  if (prefix === "u") {
    if (e.key === "v") clearAllMarks();
    else if (e.key === "d" || e.key === "y") clearFileClipboard();
    else if (e.key === "q") restoreClosedTab();
    return;
  }

  if (prefix === "c") {
    if (e.key === "w" && tab.mode === "files") promptRename();
    return;
  }

  if (prefix === "m") {
    if (e.key === "k" && tab.mode === "files") promptCreate();
    return;
  }

  if (prefix === "z") {
    if (e.key === "h") toggleHiddenFiles();
    else if (e.key === "_") setFlattenMode(true);
    else if (e.key === "0") setFlattenMode(false);
    else if (e.key === "z") setFlattenMode(!tab.flatten);
    return;
  }
}

function handleKeydown(e) {
  const tag = document.activeElement?.tagName;
  const inInput = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";

  // Ignore bare modifier presses so Shift (for G, D, T, W, V, etc.) doesn't cancel an active chord
  if (e.key === "Shift" || e.key === "Control" || e.key === "Alt" || e.key === "Meta") {
    return;
  }

  // Global shortcuts even inside inputs
  if (e.key === "F11" && window.webkit?.messageHandlers?.photonApp) {
    e.preventDefault();
    toggleFullscreen();
    return;
  }

  if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "n") {
    e.preventDefault();
    clearChord();
    spawnNewClerkWindow();
    return;
  }

  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "p") {
    e.preventDefault();
    clearChord();
    openPalette();
    return;
  }

  if (e.key === "Escape") {
    if (state.pendingChord) {
      e.preventDefault();
      clearChord();
      return;
    }
    if (state.modalOpen) {
      closeAllModals();
      return;
    }
    if (activeTab().mode === "gallery" && activeTab().galleryView === "single") {
      e.preventDefault();
      setGalleryView("grid");
      return;
    }
    const fbar = document.getElementById("filter-bar");
    if (!fbar.hidden) {
      fbar.hidden = true;
      activeTab().filter = "";
      document.getElementById("filter-input").value = "";
      applyLocalFilter();
      return;
    }
    document.getElementById("console-drawer").hidden = true;
    return;
  }

  // Modal-specific keys
  if (state.modalOpen === "palette") {
    const items = getFilteredPalette();
    if (e.key === "ArrowDown") {
      e.preventDefault();
      state.paletteIndex = Math.min(state.paletteIndex + 1, Math.max(0, items.length - 1));
      renderPaletteList();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      state.paletteIndex = Math.max(state.paletteIndex - 1, 0);
      renderPaletteList();
    } else if (e.key === "Enter" && document.activeElement?.id !== "palette-params") {
      e.preventDefault();
      executePaletteSelection(items[state.paletteIndex]);
    }
    return;
  }

  if (state.modalOpen === "input") {
    if (e.key === "Enter") {
      e.preventDefault();
      const val = document.getElementById("input-modal-field").value;
      const fn = state.inputConfirmFn;
      closeAllModals();
      if (fn) fn(val);
    }
    return;
  }

  if (state.modalOpen === "help" && (e.key === "?" || e.key === "F1")) {
    e.preventDefault();
    closeAllModals();
    return;
  }

  if (state.modalOpen === "jump" && (e.key === "`" || e.key === "'")) {
    e.preventDefault();
    closeAllModals();
    return;
  }

  if (state.modalOpen === "open_with") {
    const customIn = document.getElementById("open-with-custom");
    const opts = state.openWithOptions || [];
    if (document.activeElement === customIn) {
      if (e.key === "Enter") {
        e.preventDefault();
        executeOpenWithCustom(customIn.value);
      } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        customIn.blur();
        state.openWithIndex = clampIndex(
          state.openWithIndex + (e.key === "ArrowDown" ? 1 : -1),
          opts.length
        );
        renderOpenWithList();
      }
      return;
    }
    if (e.key === "r") {
      e.preventDefault();
      closeAllModals();
      return;
    }
    if (e.key === "/" || e.key === ":") {
      e.preventDefault();
      customIn?.focus();
      return;
    }
    if (!e.ctrlKey && !e.metaKey && !e.altKey && e.key >= "0" && e.key <= "9") {
      const pick = opts[Number(e.key)];
      if (pick) {
        e.preventDefault();
        executeOpenWithOption(pick);
      }
      return;
    }
    if (e.key === "j" || e.key === "ArrowDown") {
      e.preventDefault();
      state.openWithIndex = clampIndex(state.openWithIndex + 1, opts.length);
      renderOpenWithList();
    } else if (e.key === "k" || e.key === "ArrowUp") {
      e.preventDefault();
      state.openWithIndex = clampIndex(state.openWithIndex - 1, opts.length);
      renderOpenWithList();
    } else if (e.key === "Enter") {
      e.preventDefault();
      executeOpenWithOption(opts[state.openWithIndex]);
    }
    return;
  }

  if (inInput) {
    if (document.activeElement?.id === "filter-input" && e.key === "Enter") {
      e.preventDefault();
      document.activeElement.blur();
    }
    return;
  }

  // Alt shortcuts (tabs matching Ranger rc.conf)
  if (e.altKey && !e.ctrlKey && !e.metaKey) {
    if (e.key >= "1" && e.key <= "9") {
      const idx = Number(e.key) - 1;
      if (state.tabs[idx]) {
        e.preventDefault();
        clearChord();
        switchTab(state.tabs[idx].id);
      }
      return;
    }
    if (e.key === "ArrowRight") {
      e.preventDefault();
      clearChord();
      cycleTab(1);
      return;
    }
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      clearChord();
      cycleTab(-1);
      return;
    }
    return;
  }

  // Ctrl/Meta shortcuts (never fall through to single-letter handlers!)
  if (e.ctrlKey || e.metaKey) {
    const k = e.key.toLowerCase();
    if (k === "t" || k === "n") {
      e.preventDefault();
      clearChord();
      addNewTab();
    } else if (k === "w") {
      e.preventDefault();
      clearChord();
      closeTab(activeTab().id);
    } else if (k === "r") {
      e.preventDefault();
      clearChord();
      loadCurrentView({ refresh: true });
    } else if (k === "d") {
      e.preventDefault();
      clearChord();
      moveSelection(halfPageStep());
    } else if (k === "u") {
      e.preventDefault();
      clearChord();
      moveSelection(-halfPageStep());
    } else if (k === "f") {
      e.preventDefault();
      clearChord();
      moveSelection(fullPageStep());
    } else if (k === "b") {
      e.preventDefault();
      clearChord();
      moveSelection(-fullPageStep());
    } else if (k === "h") {
      e.preventDefault();
      clearChord();
      toggleHiddenFiles();
    }
    return;
  }

  // Active 2-key chord completion
  if (state.pendingChord) {
    handleChordSecondKey(state.pendingChord, e);
    return;
  }

  // Prefix chords (Ranger + Clerk 'w' leader)
  if (Object.prototype.hasOwnProperty.call(CHORD_HINTS, e.key)) {
    e.preventDefault();
    startChord(e.key);
    return;
  }

  const tab = activeTab();
  switch (e.key) {
    case "?":
    case "F1":
      e.preventDefault();
      state.modalOpen = "help";
      document.getElementById("help-modal").hidden = false;
      break;
    case ":":
      e.preventDefault();
      openPalette();
      break;
    case "`":
    case "'":
      e.preventDefault();
      openJumpModal();
      break;
    case "/":
    case "f":
      e.preventDefault();
      openFilterBar();
      break;
    case "~":
      e.preventDefault();
      setMode(tab.mode === "files" ? "dashboard" : "files");
      break;
    case "W":
      e.preventDefault();
      launchActiveRepoSite({ alternate: false });
      break;
    case "V":
      e.preventDefault();
      launchActiveRepoFolio({ alternate: false });
      break;
    case "Tab":
      e.preventDefault();
      cycleTab(e.shiftKey ? -1 : 1);
      break;
    case "R":
      e.preventDefault();
      loadCurrentView({ refresh: true });
      break;
    case "P":
      e.preventDefault();
      promptPinFocus();
      break;
    case "t":
      cycleSvgTheme();
      break;
    case "o":
      if (tab.mode === "files" && state.previewData?.kind === "svg") {
        state.showFacsimile = !state.showFacsimile;
        renderMillerPreview(document.getElementById("col-preview"), state.previewData);
      } else if (tab.mode === "gallery" && tab.galleryView === "single") {
        state.showFacsimile = !state.showFacsimile;
        renderGalleryStage();
      }
      break;
    case "+":
    case "=":
      if (tab.mode === "gallery" && tab.galleryView === "single") {
        e.preventDefault();
        setGalleryZoom((tab.galleryZoom || 1) + 0.25);
      }
      break;
    case "-":
      if (tab.mode === "gallery" && tab.galleryView === "single") {
        e.preventDefault();
        setGalleryZoom((tab.galleryZoom || 1) - 0.25);
      }
      break;
    case "0":
      if (tab.mode === "gallery" && tab.galleryView === "single") {
        e.preventDefault();
        setGalleryZoom(1);
      }
      break;
    case ".":
    case "Backspace":
      if (tab.mode === "files") {
        e.preventDefault();
        toggleHiddenFiles();
      }
      break;
    case "j":
    case "ArrowDown":
      e.preventDefault();
      moveSelection(tab.mode === "gallery" && tab.galleryView !== "single" ? galleryColumnCount() : 1);
      break;
    case "n":
      e.preventDefault();
      moveSelection(1);
      break;
    case "k":
    case "ArrowUp":
      e.preventDefault();
      moveSelection(tab.mode === "gallery" && tab.galleryView !== "single" ? -galleryColumnCount() : -1);
      break;
    case "N":
      e.preventDefault();
      moveSelection(-1);
      break;
    case "G":
    case "End":
      e.preventDefault();
      jumpSelection("bottom");
      break;
    case "Home":
      e.preventDefault();
      jumpSelection("top");
      break;
    case "J":
      e.preventDefault();
      moveSelection(halfPageStep());
      break;
    case "K":
      e.preventDefault();
      moveSelection(-halfPageStep());
      break;
    case "PageDown":
      e.preventDefault();
      moveSelection(fullPageStep());
      break;
    case "PageUp":
      e.preventDefault();
      moveSelection(-fullPageStep());
      break;
    case "h":
    case "ArrowLeft":
      e.preventDefault();
      if (tab.mode === "gallery") {
        moveSelection(-1);
      } else {
        navigateTo(parentPath(tab.path), { selectPath: tab.path });
      }
      break;
    case "H":
      e.preventDefault();
      navigateHistory(-1);
      break;
    case "L":
      e.preventDefault();
      navigateHistory(1);
      break;
    case "[":
      e.preventDefault();
      navigateSibling(-1);
      break;
    case "]":
      e.preventDefault();
      navigateSibling(1);
      break;
    case "l":
    case "ArrowRight":
      e.preventDefault();
      if (tab.mode === "gallery") {
        moveSelection(1);
      } else {
        activateSelection();
      }
      break;
    case "Enter":
      e.preventDefault();
      activateSelection();
      break;
    case " ":
      e.preventDefault();
      markSelection();
      break;
    case "v":
      e.preventDefault();
      invertAllMarks();
      break;
    case "a":
    case "F2":
      if (tab.mode === "files") {
        e.preventDefault();
        promptRename();
      }
      break;
    case "F7":
    case "Insert":
      if (tab.mode === "files") {
        e.preventDefault();
        promptCreate();
      }
      break;
    case "Delete":
    case "F8":
      if (tab.mode === "files") {
        e.preventDefault();
        promptTrash();
      }
      break;
    case "e":
    case "E":
      e.preventDefault();
      openExternal(getSelectedPathsForOp()[0] || tab.path, "editor");
      break;
    case "S":
      e.preventDefault();
      openExternal(tab.path, "terminal");
      break;
    case "r":
      e.preventDefault();
      openWithModal(getSelectedPathsForOp()[0] || tab.path, getSelectedPathsForOp());
      break;
    case "O":
      e.preventDefault();
      if (tab.mode === "gallery") {
        openGalleryInSvxiv();
      } else {
        openExternal(getSelectedPathsForOp()[0] || tab.path, "svxiv", getSelectedPathsForOp());
      }
      break;
    case "1":
    case "2":
    case "3":
    case "4":
    case "5":
    case "6":
      if (tab.mode === "dashboard" && state.inspectData?.context?.level === "org") {
        const map = { 1: "action_needed", 2: "dirty", 3: "non_main", 4: "docs", 5: "codex", 6: "all" };
        tab.orgPreset = map[e.key];
        tab.selectedIndex = 0;
        saveTabs();
        renderOrgDashboard(document.getElementById("dashboard-view"), state.inspectData);
      }
      break;
    default:
      break;
  }
}

async function navigateSibling(delta) {
  const tab = activeTab();
  if (!tab.path || tab.path === "/") return;
  let parentItems =
    state.listData && state.listData.path === tab.path
      ? state.listData.parent_items
      : null;
  if (!parentItems) {
    try {
      const data = await apiGet(
        `/api/list?path=${encodeURIComponent(tab.path)}&show_hidden=${tab.showHidden}`
      );
      state.listData = data;
      parentItems = data.parent_items || [];
    } catch {
      return;
    }
  }
  const siblingDirs = parentItems.filter((item) => item.is_dir);
  if (siblingDirs.length < 2) {
    showToast("No sibling directories", { ttl: 1600 });
    return;
  }
  const curIdx = siblingDirs.findIndex((item) => item.path === tab.path);
  const startIdx = curIdx >= 0 ? curIdx : 0;
  const nextIdx = (startIdx + delta + siblingDirs.length) % siblingDirs.length;
  const nextDir = siblingDirs[nextIdx];
  if (nextDir && nextDir.path !== tab.path) {
    navigateTo(nextDir.path, { mode: tab.mode });
  }
}

function activeExplorerNavList() {
  const tab = activeTab();
  if (tab.mode !== "dashboard") return null;
  return document.getElementById("src-nav-list") || document.getElementById("doc-nav-list");
}

function fullPageStep() {
  const tab = activeTab();
  if (tab.mode === "files") {
    const col = document.getElementById("col-current");
    const row = col?.querySelector(".miller-row");
    const rh = row?.offsetHeight || 28;
    return Math.max(8, Math.floor((col?.clientHeight || 420) / rh) - 1);
  }
  const nav = activeExplorerNavList();
  if (nav) {
    const row = nav.querySelector(".nav-item");
    const rh = row?.offsetHeight || 44;
    return Math.max(5, Math.floor((nav.clientHeight || 420) / rh) - 1);
  }
  return 12;
}

function halfPageStep() {
  return Math.max(4, Math.floor(fullPageStep() / 2));
}

function clampIndex(idx, len) {
  if (len <= 0) return 0;
  return Math.max(0, Math.min(idx, len - 1));
}

function selectExplorerNavIndex(nav, nextIdx) {
  const items = Array.from(nav.querySelectorAll(".nav-item"));
  if (!items.length) return;
  const clamped = clampIndex(nextIdx, items.length);
  const target = items[clamped];
  if (!target) return;
  if (target.classList.contains("doc-section-item")) {
    // Highlight section without immediately drilling in; Enter/l opens it
    items.forEach((el) => el.classList.toggle("is-selected", el === target));
    target.scrollIntoView({ block: "nearest" });
  } else {
    target.click();
    target.scrollIntoView({ block: "nearest" });
  }
}

function jumpSelection(where) {
  const tab = activeTab();
  if (tab.mode === "files") {
    const items = getFilteredMillerItems();
    if (!items.length) return;
    tab.selectedIndex = where === "top" ? 0 : items.length - 1;
    renderMillerColumns();
    return;
  }
  if (tab.mode === "dashboard" && state.inspectData?.context?.level === "org") {
    const items = filterOrgRepos(state.inspectData.repos || [], tab);
    if (!items.length) return;
    tab.selectedIndex = where === "top" ? 0 : items.length - 1;
    renderOrgDashboard(document.getElementById("dashboard-view"), state.inspectData);
    return;
  }
  const nav = activeExplorerNavList();
  if (nav) {
    const items = nav.querySelectorAll(".nav-item");
    if (!items.length) return;
    selectExplorerNavIndex(nav, where === "top" ? 0 : items.length - 1);
    return;
  }
  if (tab.mode === "gallery") {
    const items = getFilteredGalleryItems();
    if (!items.length) return;
    tab.galleryIndex = where === "top" ? 0 : items.length - 1;
    updateGallerySelection();
    return;
  }
  // Fallback for scrollable dashboards (Workspace, Repo, Home/Root, Git, Todos)
  const stage = document.querySelector(".stage-view:not([hidden])");
  if (stage) {
    stage.scrollTop = where === "top" ? 0 : stage.scrollHeight;
  }
}

function moveSelection(delta) {
  const tab = activeTab();
  if (tab.mode === "files") {
    const items = getFilteredMillerItems();
    if (!items.length) return;
    const next = clampIndex(tab.selectedIndex + delta, items.length);
    if (next === tab.selectedIndex) return;
    tab.selectedIndex = next;
    renderMillerColumns();
  } else if (tab.mode === "dashboard" && state.inspectData?.context?.level === "org") {
    const items = filterOrgRepos(state.inspectData.repos || [], tab);
    if (!items.length) return;
    const next = clampIndex(tab.selectedIndex + delta, items.length);
    if (next === tab.selectedIndex) return;
    tab.selectedIndex = next;
    renderOrgDashboard(document.getElementById("dashboard-view"), state.inspectData);
  } else if (activeExplorerNavList()) {
    const nav = activeExplorerNavList();
    const items = Array.from(nav.querySelectorAll(".nav-item"));
    if (!items.length) return;
    const cur = items.findIndex((el) => el.classList.contains("is-selected"));
    const base = cur >= 0 ? cur : 0;
    const next = clampIndex(base + delta, items.length);
    if (next === cur) return;
    selectExplorerNavIndex(nav, next);
  } else if (tab.mode === "gallery") {
    const items = getFilteredGalleryItems();
    if (!items.length) return;
    const next = clampIndex(tab.galleryIndex + delta, items.length);
    if (next === tab.galleryIndex) return;
    tab.galleryIndex = next;
    updateGallerySelection();
  } else {
    // Scroll active dashboard smoothly with j/k/J/K
    const stage = document.querySelector(".stage-view:not([hidden])");
    if (stage) stage.scrollTop += delta * 48;
  }
}

function activateSelection() {
  const tab = activeTab();
  if (tab.mode === "files") {
    const item = getFilteredMillerItems()[tab.selectedIndex];
    openMillerEntry(item);
  } else if (tab.mode === "dashboard" && state.inspectData?.context?.level === "org") {
    const repo = filterOrgRepos(state.inspectData.repos || [], tab)[tab.selectedIndex];
    if (repo) navigateTo(repo.path, { mode: "dashboard" });
  } else if (activeExplorerNavList()) {
    const nav = activeExplorerNavList();
    const sel = nav.querySelector(".nav-item.is-selected");
    if (sel) {
      if (sel.classList.contains("doc-section-item") && sel.dataset.path) {
        navigateTo(sel.dataset.path, { mode: "dashboard" });
      } else {
        sel.click();
      }
    }
  } else if (tab.mode === "gallery") {
    toggleGalleryView();
  }
}

function markSelection() {
  const tab = activeTab();
  if (tab.mode === "files") {
    const items = getFilteredMillerItems();
    const item = items[tab.selectedIndex];
    if (!item) return;
    toggleMark(item.path);
    tab.selectedIndex = clampIndex(tab.selectedIndex + 1, items.length);
    renderMillerColumns();
  } else if (tab.mode === "gallery") {
    const items = getFilteredGalleryItems();
    const item = items[tab.galleryIndex];
    if (!item) return;
    toggleMark(item.path);
    syncGalleryTileMarks();
    if (tab.galleryView === "single") {
      renderGalleryStage();
    } else {
      tab.galleryIndex = clampIndex(tab.galleryIndex + 1, items.length);
      updateGallerySelection();
    }
  }
}

function applyLocalFilter() {
  const tab = activeTab();
  renderChrome(state.inspectData?.context || state.listData?.context);
  if (tab.mode === "files") renderMillerColumns();
  else if (tab.mode === "gallery") {
    renderGalleryGrid();
    if (tab.galleryView === "single") renderGalleryStage();
  } else if (tab.mode === "todos") renderTodosList();
  else if (tab.mode === "dashboard" && state.inspectData?.context?.level === "org") {
    renderOrgDashboard(document.getElementById("dashboard-view"), state.inspectData);
  }
}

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
  document.getElementById("btn-pin-focus").addEventListener("click", promptPinFocus);
  document.getElementById("btn-palette").addEventListener("click", openPalette);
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

  // Console & Modals
  document.getElementById("btn-console-close").addEventListener("click", () => {
    document.getElementById("console-drawer").hidden = true;
  });
  document.getElementById("palette-input").addEventListener("input", () => {
    state.paletteIndex = 0;
    renderPaletteList();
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
