/** Media Contact Sheet Gallery grid and in-place Single-Image Stage viewer. */

import {
  state,
  hooks,
  svgPreviewCache,
  apiGet,
  esc,
  fmtBytes,
  parentPath,
  clampIndex,
  stopEmbeddedMedia,
  playInAudioBar,
} from "../state.js";
import { fileIcon } from "../icons.js";
import {
  mountSvgIntoShadow,
  resetTileQueue,
  enqueueTileLoad,
} from "../svg.js";
import {
  activeTab,
  navigateTo,
  renderChrome,
  toggleMark,
} from "../tabs.js";
import { openExternal } from "../actions.js";

// ---- 3. Media Contact Sheet Gallery View ----
export async function loadGalleryView() {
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

export function getFilteredGalleryItems() {
  const tab = activeTab();
  let items = state.mediaData?.items || [];
  if (tab.filter) {
    const q = tab.filter.toLowerCase();
    items = items.filter((i) => i.rel_path.toLowerCase().includes(q));
  }
  return items;
}

export function galleryColumnCount() {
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

export function syncGalleryTileMarks() {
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

export function updateGallerySelection() {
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

export function setGalleryView(viewMode) {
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

export function toggleGalleryView() {
  const tab = activeTab();
  setGalleryView(tab.galleryView === "single" ? "grid" : "single");
}

export function setGalleryZoom(nextZoom) {
  const tab = activeTab();
  tab.galleryZoom = Math.max(0.25, Math.min(4, Math.round(nextZoom * 100) / 100));
  const wrap = document.querySelector("#gallery-stage .gallery-stage-zoom-wrap");
  if (wrap) wrap.style.setProperty("--stage-zoom", String(tab.galleryZoom));
  const lbl = document.getElementById("stage-zoom-val");
  if (lbl) lbl.textContent = `${Math.round(tab.galleryZoom * 100)}%`;
}

export function openGalleryInSvxiv() {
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
export async function renderGalleryStage() {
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

  document.getElementById("stage-prev")?.addEventListener("click", () => hooks.moveSelection?.(-1));
  document.getElementById("stage-next")?.addEventListener("click", () => hooks.moveSelection?.(1));
  document.getElementById("stage-edge-prev")?.addEventListener("click", () => hooks.moveSelection?.(-1));
  document.getElementById("stage-edge-next")?.addEventListener("click", () => hooks.moveSelection?.(1));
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
    if (item.media_type === "audio") {
      wrap.querySelector("audio.gallery-stage-media")?.addEventListener("play", (ev) => {
        ev.currentTarget.pause();
        playInAudioBar(rawUrl, item.name);
      });
    }
    return;
  }

  if (item.path.toLowerCase().endsWith(".pdf")) {
    const rawUrl = `/api/raw?path=${encodeURIComponent(item.path)}`;
    wrap.innerHTML = `<iframe class="gallery-stage-pdf" src="${esc(rawUrl)}" title="${esc(item.name)}"></iframe>`;
    return;
  }

  wrap.innerHTML = `<div class="empty-box">${esc(item.rel_path)} (${esc(item.media_type)}) — press <kbd>e</kbd> to edit or click Files</div>`;
}

export function renderGalleryGrid() {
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
