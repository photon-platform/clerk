/** Ranger 3-column Miller file browser and rich syntax/SVG/media live preview pane. */

import {
  state,
  apiGet,
  esc,
  fmtBytes,
  showToast,
  stopEmbeddedMedia,
  playInAudioBar,
} from "../state.js";
import { classifyFileVisual, fileIcon, fileNameClass } from "../icons.js";
import { mountSvgIntoShadow, cycleSvgTheme } from "../svg.js";
import {
  activeTab,
  saveTabs,
  navigateTo,
  setMode,
  renderChrome,
  updateClipboardIndicator,
} from "../tabs.js";
import { openExternal } from "../actions.js";
import { openWithModal } from "../modals.js";

const _NAT_COLLATOR = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

function _itemExt(name) {
  const idx = name.lastIndexOf(".");
  return idx > 0 ? name.slice(idx + 1).toLowerCase() : "";
}

function _effectiveSize(item, dirSizes) {
  if (item.is_dir && dirSizes && Object.prototype.hasOwnProperty.call(dirSizes, item.path)) {
    return dirSizes[item.path];
  }
  return item.size_bytes || 0;
}

export function setMillerSort(sortBy, { toggleReverse = false } = {}) {
  const tab = activeTab();
  if (toggleReverse) {
    tab.sortReverse = !tab.sortReverse;
  } else if (sortBy) {
    tab.sortBy = sortBy;
    tab.sortReverse = sortBy === "size" || sortBy === "mtime";
  }
  saveTabs();
  renderMillerColumns();
  const dir = tab.sortReverse ? "desc" : "asc";
  showToast(`Sort: ${tab.sortBy} (${dir})`, { ttl: 1500 });
}

export async function computeMillerDirSizes() {
  const tab = activeTab();
  if (tab.mode !== "files") return;
  showToast(`Scanning directory sizes for ${tab.path}...`, { ttl: 1800 });
  try {
    const res = await apiGet(
      `/api/system/sizes?path=${encodeURIComponent(tab.path)}&include_hidden=${tab.showHidden}&max_items=200`
    );
    const map = {};
    (res.items || []).forEach((e) => {
      map[e.path] = e.size_bytes || 0;
    });
    tab.dirSizes = { ...(tab.dirSizes || {}), ...map };
    renderMillerColumns();
    showToast(`Directory sizes ready (${res.elapsed_ms} ms)`, { variant: "ok", ttl: 2000 });
  } catch (err) {
    showToast(`Size scan failed: ${err.message}`, { variant: "err" });
  }
}

// ---- 2. Ranger 3-Column Miller View ----
export async function loadMillerView() {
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

export function getFilteredMillerItems() {
  const tab = activeTab();
  let items = [...(state.listData?.items || [])];
  if (tab.filter) {
    const q = tab.filter.toLowerCase();
    items = items.filter((e) => e.name.toLowerCase().includes(q));
  }
  const sortBy = tab.sortBy || "natural";
  const rev = Boolean(tab.sortReverse);
  const dirSizes = tab.dirSizes || {};
  const sign = rev ? -1 : 1;

  items.sort((a, b) => {
    // Keep directories grouped first (matching Ranger sort_directories_first true)
    if (a.is_dir !== b.is_dir) return a.is_dir ? -1 : 1;
    let cmp = 0;
    if (sortBy === "size") {
      cmp = _effectiveSize(a, dirSizes) - _effectiveSize(b, dirSizes);
    } else if (sortBy === "mtime") {
      cmp = (a.mtime || 0) - (b.mtime || 0);
    } else if (sortBy === "ext") {
      cmp = _NAT_COLLATOR.compare(_itemExt(a.name), _itemExt(b.name));
    }
    if (cmp !== 0) return cmp * sign;
    return _NAT_COLLATOR.compare(a.name, b.name) * sign;
  });
  return items;
}


export function renderMillerColumns() {
  const tab = activeTab();
  const data = state.listData;
  if (!data) return;

  const sortSel = document.getElementById("miller-sort");
  if (sortSel) sortSel.value = tab.sortBy || "natural";
  const revBtn = document.getElementById("btn-sort-rev");
  if (revBtn) {
    revBtn.textContent = tab.sortReverse ? "↓" : "↑";
    revBtn.classList.toggle("is-on", Boolean(tab.sortReverse));
  }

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
    const dirSize = item.is_dir ? (tab.dirSizes || {})[item.path] : undefined;
    const sizeText = dirSize !== undefined ? fmtBytes(dirSize) : fmtBytes(item.size_bytes);
    const metaHtml = item.has_git
      ? `${dirSize !== undefined ? `${fmtBytes(dirSize)} ` : ""}<span class="mini-git-tag">git</span>`
      : sizeText;
    row.innerHTML = `
      <div class="row-left">
        ${fileIcon(item)}
        <span class="${fileNameClass(item)}">${esc(item.name)}</span>
      </div>
      <span class="row-meta">${metaHtml}</span>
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
  if (selected) {
    const jumpLine = tab.pendingJumpLine;
    tab.pendingJumpLine = null;
    loadMillerPreview(selected.path, { jumpLine });
  }
}

export function openMillerEntry(entry) {
  if (!entry) return;
  if (entry.is_dir) {
    navigateTo(entry.path, { mode: "files" });
  } else {
    openExternal(entry.path, "default");
  }
}

let previewSeq = 0;
export async function loadMillerPreview(path, { jumpLine = null } = {}) {
  const seq = ++previewSeq;
  const pane = document.getElementById("col-preview");
  stopEmbeddedMedia(pane);
  pane.innerHTML = '<div class="empty-box">Loading preview...</div>';
  try {
    const data = await apiGet(`/api/preview?path=${encodeURIComponent(path)}`);
    if (seq !== previewSeq) return;
    state.previewData = data;
    await renderMillerPreview(pane, data);
    if (jumpLine) {
      const lineEl = pane.querySelector(`.code-line[data-line="${jumpLine}"]`);
      if (lineEl) {
        lineEl.scrollIntoView({ behavior: "smooth", block: "center" });
        lineEl.classList.add("is-flash");
      }
    }
  } catch (err) {
    if (seq !== previewSeq) return;
    pane.innerHTML = `<div class="empty-box">Preview unavailable: ${esc(err.message)}</div>`;
  }
}

export async function renderMillerPreview(pane, data) {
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
        <div class="toolbar-group">
          ${data.kind === "audio" ? `<button id="prev-audio-bar-btn" class="tool-btn ok" title="Play in persistent bottom Mini-Player">♪ Mini-Player</button>` : ""}
          <button id="prev-mpv-pop" class="tool-btn accent">Open in mpv</button>
        </div>
      </div>
      <div class="preview-body">
        <${tag} class="preview-media" controls src="${esc(data.raw_url)}"></${tag}>
      </div>
    `;
    document.getElementById("prev-mpv-pop")?.addEventListener("click", () => openExternal(data.path, "mpv"));
    if (data.kind === "audio") {
      document.getElementById("prev-audio-bar-btn")?.addEventListener("click", () =>
        playInAudioBar(data.raw_url, data.name)
      );
      pane.querySelector("audio.preview-media")?.addEventListener("play", (ev) => {
        ev.currentTarget.pause();
        playInAudioBar(data.raw_url, data.name);
      });
    }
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
