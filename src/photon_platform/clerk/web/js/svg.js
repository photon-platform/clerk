/** Shared svxiv Shadow-DOM Constructable Stylesheet SVG engine & tile loader queue. */

import { SVG_THEMES, state, hooks } from "./state.js";

const sheetCache = new Map();

export async function getStyleSheet(channel) {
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

export async function mountSvgIntoShadow(hostEl, preview) {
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

export function resetTileQueue() {
  tileQueue.length = 0;
}

export function enqueueTileLoad(fn) {
  tileQueue.push(fn);
  pumpTileQueue();
}

export function pumpTileQueue() {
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


// ---- Theme Cycling ----
export function cycleSvgTheme() {
  const idx = SVG_THEMES.indexOf(state.svgTheme);
  state.svgTheme = SVG_THEMES[(idx + 1) % SVG_THEMES.length];
  document.body.dataset.svgTheme = state.svgTheme;
  hooks.saveTabs?.();
  const btn = document.getElementById("btn-gallery-theme");
  if (btn) btn.textContent = `Theme: ${state.svgTheme}`;
  const tab = hooks.activeTab();
  if (tab.mode === "files" && state.previewData?.kind === "svg") {
    hooks.renderMillerPreview?.(document.getElementById("col-preview"), state.previewData);
  } else if (tab.mode === "gallery") {
    if (tab.galleryView === "single") hooks.renderGalleryStage?.();
    else hooks.renderGalleryGrid?.();
  }
}
