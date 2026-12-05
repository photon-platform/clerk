/** Command Palette, Quick-Jump Bookmarks, Ranger Open With (r), and Input modals. */

import {
  state,
  hooks,
  apiGet,
  apiPost,
  apiDelete,
  esc,
  basename,
  parentPath,
  clampIndex,
  isPhotonApp,
  showToast,
} from "./state.js";
import { fileIcon } from "./icons.js";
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
  [
    "palette-modal",
    "jump-modal",
    "open-with-modal",
    "quick-find-modal",
    "grep-modal",
    "input-modal",
    "help-modal",
  ].forEach((id) => {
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
    const wrap = document.createElement("div");
    wrap.className = "jump-row-wrap";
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
      navigateTo(path, { mode: activeTab().mode === "files" ? "files" : "dashboard" });
    });
    const delBtn = document.createElement("button");
    delBtn.className = "tool-btn danger jump-del-btn";
    delBtn.title = `Remove custom bookmark g${key}`;
    delBtn.textContent = "×";
    delBtn.addEventListener("click", async (e) => {
      e.stopPropagation();
      try {
        const res = await apiDelete(`/api/bookmarks/${encodeURIComponent(key)}`);
        if (res.ok) {
          state.bookmarks = res.bookmarks || state.bookmarks;
          showToast(res.removed ? `Removed bookmark g${key}` : `g${key} is a built-in bookmark`, { ttl: 1800 });
          openJumpModal();
        }
      } catch (err) {
        showToast(`Delete bookmark failed: ${err.message}`, { variant: "err" });
      }
    });
    wrap.append(btn, delBtn);
    body.appendChild(wrap);
  });

  // Quick action: bookmark current directory
  const addBm = document.createElement("button");
  addBm.className = "jump-btn";
  addBm.innerHTML = `
    <div>
      <div><span class="pill accent">+ mb</span> <strong>Bookmark Current Directory</strong></div>
      <div class="muted">${esc(activeTab().path)}</div>
    </div>
  `;
  addBm.addEventListener("click", () => {
    closeAllModals();
    promptAddBookmark();
  });
  body.appendChild(addBm);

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

export function promptAddBookmark() {
  const curPath = activeTab().path;
  openInputModal({
    title: "Save Custom Bookmark (g<key>)",
    desc: `Assign a 1-character shortcut for ${curPath} (saved to ~/.config/clerk/bookmarks.toml)`,
    placeholder: "Single key (e.g. b, k, x, 1)...",
    onConfirm: async (rawKey) => {
      const k = (rawKey || "").trim();
      if (!k) return;
      try {
        const res = await apiPost("/api/bookmarks", { key: k.slice(0, 1), path: curPath });
        if (!res.ok) {
          showToast(res.error || "Invalid bookmark key", { variant: "err" });
          return;
        }
        state.bookmarks = res.bookmarks || state.bookmarks;
        showToast(`Saved bookmark g${res.key} → ${basename(res.path)}`, { variant: "ok", ttl: 2400 });
      } catch (err) {
        showToast(`Bookmark failed: ${err.message}`, { variant: "err" });
      }
    },
  });
}

// ---- Global Fuzzy Repo & File Finder (Ctrl+K) ----
let quickFindSeq = 0;
export async function openQuickFinder() {
  closeAllModals();
  state.modalOpen = "quick_find";
  state.quickIndex = 0;
  const input = document.getElementById("quick-find-input");
  input.value = "";
  document.getElementById("quick-find-modal").hidden = false;
  input.focus();
  await runQuickFinder("");
}

export async function runQuickFinder(query) {
  const seq = ++quickFindSeq;
  const tab = activeTab();
  const meta = document.getElementById("quick-find-meta");
  if (meta) meta.textContent = "Searching...";
  try {
    const url = `/api/search/quick?q=${encodeURIComponent(query || "")}&path=${encodeURIComponent(tab.path)}&limit=60`;
    const res = await apiGet(url);
    if (seq !== quickFindSeq) return;
    const combined = [
      ...(res.repos || []).map((r) => ({ ...r, _group: "repo" })),
      ...(res.files || []).map((f) => ({ ...f, _group: "file" })),
    ];
    state.quickItems = combined;
    state.quickIndex = 0;
    if (meta) {
      meta.textContent = `${(res.repos || []).length} repos · ${(res.files || []).length} files (${res.elapsed_ms} ms)`;
    }
    renderQuickFinderList();
  } catch (err) {
    if (seq !== quickFindSeq) return;
    if (meta) meta.textContent = `Error: ${err.message}`;
  }
}

export function renderQuickFinderList() {
  const list = document.getElementById("quick-find-list");
  if (!list) return;
  const items = state.quickItems || [];
  if (!items.length) {
    list.innerHTML = '<div class="empty-box">No matching repositories or files.</div>';
    return;
  }
  state.quickIndex = clampIndex(state.quickIndex, items.length);
  list.innerHTML = items
    .map((item, idx) => {
      const sel = idx === state.quickIndex ? "is-selected" : "";
      if (item._group === "repo") {
        return `
          <div class="palette-row ${sel}" data-idx="${idx}">
            <div class="row-left">
              ${fileIcon({ is_dir: true, has_git: true, name: item.name })}
              <strong>${esc(item.slug)}</strong>
              <span class="pill accent">${esc(item.archetype)}</span>
              ${item.is_dirty ? '<span class="pill danger">dirty</span>' : ""}
            </div>
            <span class="muted">${esc(item.branch || "")}</span>
          </div>`;
      }
      return `
        <div class="palette-row ${sel}" data-idx="${idx}">
          <div class="row-left">
            ${fileIcon(item)}
            <span>${esc(item.rel_path)}</span>
          </div>
          <span class="pill">${esc(item.file_kind || "file")}</span>
        </div>`;
    })
    .join("");

  list.querySelectorAll(".palette-row").forEach((row) => {
    row.addEventListener("click", (e) => {
      const idx = Number(row.dataset.idx);
      executeQuickFinderSelection(items[idx], { openFiles: e.shiftKey });
    });
  });
  list.querySelector(".palette-row.is-selected")?.scrollIntoView({ block: "nearest" });
}

export function executeQuickFinderSelection(item, { openFiles = false } = {}) {
  if (!item) return;
  closeAllModals();
  if (item._group === "repo") {
    navigateTo(item.path, { mode: openFiles ? "files" : "dashboard" });
  } else {
    navigateTo(parentPath(item.path), { mode: "files", selectPath: item.path });
  }
}

// ---- Ripgrep Content Search Modal (Ctrl+Shift+F) ----
let grepSeq = 0;
export function openGrepModal() {
  closeAllModals();
  state.modalOpen = "grep";
  state.grepMatches = [];
  state.grepIndex = 0;
  const tab = activeTab();
  const scope = state.inspectData?.repo?.path || state.listData?.context?.project_root || tab.path;
  document.getElementById("grep-scope").textContent = scope;
  const inp = document.getElementById("grep-input");
  const list = document.getElementById("grep-list");
  document.getElementById("grep-meta").textContent = "Type at least 2 characters";
  if (list) list.innerHTML = '<div class="empty-box">Enter a search query above...</div>';
  document.getElementById("grep-modal").hidden = false;
  inp.focus();
  inp.select();
  if (inp.value.trim().length >= 2) runGrepSearch();
}

export async function runGrepSearch() {
  const q = (document.getElementById("grep-input")?.value || "").trim();
  const glob = (document.getElementById("grep-glob")?.value || "").trim();
  const meta = document.getElementById("grep-meta");
  const list = document.getElementById("grep-list");
  state.grepQuery = q;
  if (q.length < 2) {
    state.grepMatches = [];
    if (meta) meta.textContent = "Type at least 2 characters";
    if (list) list.innerHTML = '<div class="empty-box">Enter a search query above...</div>';
    return;
  }
  const seq = ++grepSeq;
  const scope = document.getElementById("grep-scope")?.textContent || activeTab().path;
  if (meta) meta.textContent = "Searching...";
  try {
    const params = new URLSearchParams({ q, path: scope, limit: "120" });
    if (glob) params.set("glob", glob);
    const res = await apiGet(`/api/search/grep?${params.toString()}`);
    if (seq !== grepSeq) return;
    state.grepMatches = res.matches || [];
    state.grepIndex = 0;
    if (meta) {
      meta.textContent = `${res.total}${res.truncated ? "+" : ""} matches via ${res.backend} (${res.elapsed_ms} ms)`;
    }
    renderGrepList();
  } catch (err) {
    if (seq !== grepSeq) return;
    if (meta) meta.textContent = `Search error: ${err.message}`;
  }
}

function _highlightSnippet(text, query) {
  const safe = esc(text);
  if (!query) return safe;
  const escQ = esc(query).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  try {
    return safe.replace(new RegExp(escQ, "gi"), (m) => `<mark class="grep-hit">${m}</mark>`);
  } catch {
    return safe;
  }
}

export function renderGrepList() {
  const list = document.getElementById("grep-list");
  if (!list) return;
  const matches = state.grepMatches || [];
  if (!matches.length) {
    list.innerHTML = '<div class="empty-box">No content matches found.</div>';
    return;
  }
  state.grepIndex = clampIndex(state.grepIndex, matches.length);
  list.innerHTML = matches
    .map(
      (m, idx) => `
      <div class="grep-row ${idx === state.grepIndex ? "is-selected" : ""}" data-idx="${idx}">
        <div class="grep-row-top">
          <div class="row-left">
            ${fileIcon({ name: m.name })}
            <strong>${esc(m.rel_path)}</strong>
          </div>
          <span class="pill accent">L${esc(m.line)}:${esc(m.col)}</span>
        </div>
        <div class="grep-snippet">${_highlightSnippet(m.text || "", state.grepQuery)}</div>
      </div>`
    )
    .join("");

  list.querySelectorAll(".grep-row").forEach((row) => {
    row.addEventListener("click", () => executeGrepMatch(matches[Number(row.dataset.idx)]));
  });
  list.querySelector(".grep-row.is-selected")?.scrollIntoView({ block: "nearest" });
}

export function executeGrepMatch(match) {
  if (!match) return;
  closeAllModals();
  navigateTo(parentPath(match.path), {
    mode: "files",
    selectPath: match.path,
    jumpLine: match.line,
  });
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
