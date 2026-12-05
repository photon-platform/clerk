/** Command Palette, Quick-Jump Bookmarks, Ranger Open With (r), and Input modals. */

import {
  state,
  hooks,
  apiGet,
  apiPost,
  esc,
  basename,
  clampIndex,
  isPhotonApp,
  showToast,
} from "./state.js";
import {
  activeTab,
  navigateTo,
  getSelectedPathsForOp,
  updateFocusPill,
} from "./tabs.js";
import { runRegisteredAction } from "./actions.js";

export function openInputModal({ title, desc = "", value = "", placeholder = "", extraHtml = "", onConfirm }) {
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

export function closeAllModals() {
  state.modalOpen = null;
  state.inputConfirmFn = null;
  ["palette-modal", "jump-modal", "open-with-modal", "input-modal", "help-modal"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.hidden = true;
  });
}

export function promptRename() {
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
      hooks.loadCurrentView?.();
    },
  });
}

export function promptCreate() {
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
      hooks.loadCurrentView?.();
    },
  });
}

export function promptTrash() {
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
      hooks.loadCurrentView?.();
    },
  });
}

export function promptPinFocus() {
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
export async function openPalette() {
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

export function getFilteredPalette() {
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

export function renderPaletteList() {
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

export async function executePaletteSelection(action) {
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
export async function openJumpModal() {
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
export async function openWithModal(targetPath, paths = []) {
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

export function renderOpenWithList() {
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

export async function executeOpenWithOption(opt) {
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

export async function executeOpenWithCustom(cmdStr) {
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
