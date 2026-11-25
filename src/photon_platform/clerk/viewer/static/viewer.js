"use strict";

(() => {
  // Resolve session ID from svxiv://app/<sid>/index.html
  const pathParts = window.location.pathname.split("/").filter(Boolean);
  const SESSION = pathParts.length >= 2 ? pathParts[0] : "";
  const route = (host, suffix = "") => {
    const segs = [SESSION, suffix].filter(Boolean).join("/");
    return segs ? `svxiv://${host}/${segs}` : `svxiv://${host}`;
  };

  const bridge = (payload) => {
    try {
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.svxiv) {
        window.webkit.messageHandlers.svxiv.postMessage(payload);
      }
    } catch (_err) {
      // Running outside WebKit bridge (e.g. unit preview)
    }
  };

  const SPLIT_MODES = ["off", "paired", "dark-light", "marked"];
  const OPACITY_STEPS = [1.0, 0.4, 0.0];
  const LAYER_KEYS = [
    { key: "1", id: "elements", label: "#elements" },
    { key: "2", id: "graphics", label: "#graphics" },
    { key: "3", id: "points", label: "#points" },
    { key: "4", id: "labels", label: "#labels" },
    { key: "5", id: "highlights", label: "#highlights" },
    { key: "6", id: "facsimile", label: ".facsimile" },
  ];

  // Constructable CSSStyleSheet registry shared across all Shadow Roots
  const sheets = {
    base: new CSSStyleSheet(),
    theme: new CSSStyleSheet(),
    user: new CSSStyleSheet(),
    override: new CSSStyleSheet(),
    themes: new Map(),     // themeName -> CSSStyleSheet (for dark/light split)
    profiles: new Map(),   // profileName -> CSSStyleSheet
    repos: new Map(),      // repoCssId -> CSSStyleSheet
  };
  const cssFetches = new Map();

  const state = {
    renderMode: false,
    config: null,
    themes: ["dark", "light", "parchment", "print", "checker"],
    profiles: ["auto", "publish", "explorer", "medallion", "raw"],
    allItems: [],
    filtered: [],          // indices into allItems
    cursor: 0,             // index into filtered
    mode: "single",        // "single" | "grid"
    marked: new Set(),     // item.i values
    theme: "dark",
    profile: "auto",
    repoCssEnabled: true,
    facsimileIdx: 0,       // index into OPACITY_STEPS
    hiddenLayers: new Set(),
    inspectEnabled: false,
    wireframeEnabled: false,
    splitIdx: 0,           // index into SPLIT_MODES
    splitRatio: 0.5,
    barVisible: true,
    filterQuery: "",
    filterOpen: false,
    chord: null,           // null | "layer" | "ctrlx"
    numPrefix: "",
    tileSize: 200,
    tileGap: 12,
    zoomMode: "fit",       // "fit" | "width" | "height" | "actual" | "custom"
    zoom: 1,
    tx: 0,
    ty: 0,
    contentW: 800,
    contentH: 600,
  };

  // Preload ring LRU for Single View (item.i -> entry)
  const PRELOAD_CAP = 8;
  const preloadRing = new Map();
  // Metadata/markup cache for SVG payloads (item.i -> svgJson, capped)
  const SVG_DATA_CAP = 64;
  const svgDataCache = new Map();
  // Active Shadow Root hosts so global profile/theme/layer toggles update in <1ms
  const mountedHosts = new Set();

  // Virtualized Grid state
  const gridState = {
    cols: 4,
    rowH: 236,
    mounted: new Map(),    // filteredPos -> { el, abort, itemIndex, idleId }
    inflight: 0,
    queue: [],
    rafPending: false,
  };

  // DOM refs
  const $ = (id) => document.getElementById(id);
  const elViewport = $("viewport");
  const elSingleView = $("single-view");
  const elStageFrame = $("stage-frame");
  const elSingleRing = $("single-ring");
  const elSplitSecondary = $("split-secondary");
  const elSplitSecondaryContent = $("split-secondary-content");
  const elSplitHandle = $("split-handle");
  const elSplitBadges = $("split-badges");
  const elSplitBadgeLeft = $("split-badge-left");
  const elSplitBadgeRight = $("split-badge-right");
  const elWireframeHost = $("wireframe-host");
  const elGridView = $("grid-view");
  const elGridSpacer = $("grid-spacer");
  const elGridLayer = $("grid-layer");
  const elEmptyState = $("empty-state");
  const elInspectHud = $("inspect-hud");
  const elInspectBody = $("inspect-body");
  const elChordBanner = $("chord-banner");
  const elToast = $("toast");
  const elHelpOverlay = $("help-overlay");
  const elFilterBar = $("filter-bar");
  const elFilterInput = $("filter-input");
  const elFilterCount = $("filter-count");
  const elStatusBar = $("status-bar");
  const elBarIndex = $("bar-index");
  const elBarMark = $("bar-mark");
  const elBarName = $("bar-name");
  const elBarFilterBadge = $("bar-filter-badge");
  const elBarSplit = $("bar-split");
  const elBarLayers = $("bar-layers");
  const elBarOpacity = $("bar-opacity");
  const elBarProfile = $("bar-profile");
  const elBarRepoCss = $("bar-repo-css");
  const elBarTheme = $("bar-theme");
  const elBarZoom = $("bar-zoom");
  const elBarMarkedCount = $("bar-marked-count");

  let toastTimer = null;
  const showToast = (msg, ms = 2200) => {
    if (state.renderMode) return;
    elToast.textContent = msg;
    elToast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      elToast.hidden = true;
    }, ms);
  };

  const fetchText = async (url, signal) => {
    const resp = await fetch(url, signal ? { signal } : undefined);
    if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${url}`);
    return resp.text();
  };

  const fetchJson = async (url, signal) => {
    const resp = await fetch(url, signal ? { signal } : undefined);
    if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${url}`);
    return resp.json();
  };

  const ensureThemeSheet = async (themeName) => {
    if (sheets.themes.has(themeName)) return sheets.themes.get(themeName);
    const key = `theme:${themeName}`;
    if (!cssFetches.has(key)) {
      cssFetches.set(
        key,
        fetchText(route("css", `theme/${themeName}`)).then((css) => {
          const sheet = new CSSStyleSheet();
          sheet.replaceSync(css);
          sheets.themes.set(themeName, sheet);
          return sheet;
        })
      );
    }
    return cssFetches.get(key);
  };

  const ensureProfileSheet = async (profileName) => {
    if (!profileName || profileName === "raw" || profileName === "auto") {
      if (!sheets.profiles.has("raw")) {
        const empty = new CSSStyleSheet();
        empty.replaceSync("");
        sheets.profiles.set("raw", empty);
      }
      return sheets.profiles.get("raw");
    }
    if (sheets.profiles.has(profileName)) return sheets.profiles.get(profileName);
    const key = `profile:${profileName}`;
    if (!cssFetches.has(key)) {
      cssFetches.set(
        key,
        fetchText(route("css", `profile/${profileName}`)).then((css) => {
          const sheet = new CSSStyleSheet();
          sheet.replaceSync(css);
          sheets.profiles.set(profileName, sheet);
          return sheet;
        })
      );
    }
    return cssFetches.get(key);
  };

  const ensureRepoCssSheet = async (repoCssId) => {
    if (!repoCssId) return null;
    if (sheets.repos.has(repoCssId)) return sheets.repos.get(repoCssId);
    const key = `repo:${repoCssId}`;
    if (!cssFetches.has(key)) {
      cssFetches.set(
        key,
        fetchText(route("css", `repo/${repoCssId}`)).then((css) => {
          const sheet = new CSSStyleSheet();
          sheet.replaceSync(css);
          sheets.repos.set(repoCssId, sheet);
          return sheet;
        })
      );
    }
    return cssFetches.get(key);
  };

  const rebuildOverrideSheet = () => {
    const opacity = OPACITY_STEPS[state.facsimileIdx];
    const rules = [];
    if (opacity < 1.0) {
      rules.push(`.facsimile-img { opacity: ${opacity} !important; }`);
    }
    for (const layer of LAYER_KEYS) {
      if (state.hiddenLayers.has(layer.id)) {
        if (layer.id === "facsimile") {
          rules.push(`.facsimile-img { opacity: 0 !important; }`);
        } else {
          rules.push(`#${layer.id} { display: none !important; }`);
        }
      }
    }
    sheets.override.replaceSync(rules.join("\n"));
  };

  const isLightTheme = (name) => name === "light" || name === "parchment" || name === "print";

  const applyShadowConfig = async (hostMeta) => {
    const { shadowRoot, rootEl, detectedProfile, repoCssId, themeOverride } = hostMeta;
    const effTheme = themeOverride || state.theme;
    const effProfile = state.profile === "auto" ? detectedProfile : state.profile;

    rootEl.dataset.theme = effTheme;
    rootEl.classList.toggle("light-mode", isLightTheme(effTheme));
    rootEl.classList.toggle("light-theme", isLightTheme(effTheme));

    const adopted = [sheets.base];
    if (effProfile !== "raw") {
      const themeSheet = await ensureThemeSheet(effTheme);
      const profileSheet = await ensureProfileSheet(effProfile);
      adopted.push(themeSheet, profileSheet);
    }
    if (state.repoCssEnabled && repoCssId) {
      const repoSheet = await ensureRepoCssSheet(repoCssId);
      if (repoSheet) adopted.push(repoSheet);
    }
    adopted.push(sheets.user, sheets.override);
    shadowRoot.adoptedStyleSheets = adopted;
  };

  const refreshAllShadowHosts = async () => {
    const tasks = [];
    for (const hostMeta of mountedHosts) {
      if (!hostMeta.hostEl.isConnected && !hostMeta.pinnedInRing) {
        mountedHosts.delete(hostMeta);
        continue;
      }
      tasks.push(applyShadowConfig(hostMeta));
    }
    await Promise.all(tasks);
  };

  const mountSvgHost = async (hostEl, svgData, opts = {}) => {
    const shadowRoot = hostEl.shadowRoot || hostEl.attachShadow({ mode: "open" });
    shadowRoot.innerHTML = "";
    const rootEl = document.createElement("div");
    rootEl.className = "svxiv-root";
    rootEl.innerHTML = svgData.markup;
    shadowRoot.appendChild(rootEl);

    const hostMeta = {
      hostEl,
      shadowRoot,
      rootEl,
      detectedProfile: svgData.profile || "raw",
      repoCssId: svgData.repoCssId || null,
      themeOverride: opts.themeOverride || null,
      pinnedInRing: Boolean(opts.pinnedInRing),
    };
    hostEl.__svxivMeta = hostMeta;
    mountedHosts.add(hostMeta);
    await applyShadowConfig(hostMeta);
    return hostMeta;
  };

  const getSvgData = async (itemIndex, signal) => {
    if (svgDataCache.has(itemIndex)) {
      const cached = svgDataCache.get(itemIndex);
      svgDataCache.delete(itemIndex);
      svgDataCache.set(itemIndex, cached);
      return cached;
    }
    const data = await fetchJson(route("svg", String(itemIndex)), signal);
    svgDataCache.set(itemIndex, data);
    if (svgDataCache.size > SVG_DATA_CAP) {
      const oldestKey = svgDataCache.keys().next().value;
      svgDataCache.delete(oldestKey);
    }
    return data;
  };

  const currentItem = () => {
    if (!state.filtered.length) return null;
    const clamped = Math.max(0, Math.min(state.filtered.length - 1, state.cursor));
    state.cursor = clamped;
    return state.allItems[state.filtered[clamped]] || null;
  };

  const getMarkedPaths = () => {
    const out = [];
    for (const item of state.allItems) {
      if (state.marked.has(item.i)) out.push(item.path);
    }
    return out;
  };

  const syncMarksToHost = () => {
    bridge({ action: "marks", marked: getMarkedPaths() });
  };

  // --- Zoom & Pan Math ---
  const normalizeStageSize = (naturalW, naturalH, isSvg) => {
    const w = naturalW > 0 ? naturalW : 800;
    const h = naturalH > 0 ? naturalH : 600;
    if (isSvg) {
      const maxDim = Math.max(w, h);
      if (maxDim < 400) {
        const scale = 960 / maxDim;
        return [w * scale, h * scale];
      }
    }
    return [w, h];
  };

  const MAX_STAGE_DIM = 8192;

  const computeStageSize = (naturalW, naturalH, isSvg = false) => {
    const [w, h] = normalizeStageSize(naturalW, naturalH, isSvg);
    state.contentW = w;
    state.contentH = h;
  };

  const updateSplitPosition = () => {
    const screenPct = state.splitRatio * 100;
    elViewport.style.setProperty("--split-screen", `${screenPct.toFixed(2)}%`);
    const rect = elSingleView.getBoundingClientRect();
    const handleX = state.splitRatio * rect.width;
    const stageW = Math.max(1, state.contentW * state.zoom);
    const stagePct = Math.max(0, Math.min(100, ((handleX - state.tx) / stageW) * 100));
    elStageFrame.style.setProperty("--split-stage", `${stagePct.toFixed(3)}%`);
  };

  const getFitZoom = () => {
    const rect = elSingleView.getBoundingClientRect();
    const pad = state.renderMode ? 0 : 24;
    const availW = Math.max(32, rect.width - pad * 2);
    const availH = Math.max(32, rect.height - pad * 2);
    return Math.min(availW / state.contentW, availH / state.contentH);
  };

  const applyTransform = () => {
    const maxBase = Math.max(1, state.contentW, state.contentH);
    const maxRaw = maxBase * state.zoom;
    const layoutScale = maxRaw > MAX_STAGE_DIM ? MAX_STAGE_DIM / maxBase : state.zoom;
    const residualScale = state.zoom / layoutScale;

    elStageFrame.style.width = `${(state.contentW * layoutScale).toFixed(2)}px`;
    elStageFrame.style.height = `${(state.contentH * layoutScale).toFixed(2)}px`;
    elStageFrame.style.left = `${state.tx.toFixed(2)}px`;
    elStageFrame.style.top = `${state.ty.toFixed(2)}px`;
    elStageFrame.style.transform =
      residualScale > 1.0001 ? `scale(${residualScale.toFixed(5)})` : "none";

    updateSplitPosition();
    updateStatusBar();
  };

  const setZoomMode = (mode) => {
    state.zoomMode = mode;
    const rect = elSingleView.getBoundingClientRect();
    const pad = state.renderMode ? 0 : 24;
    const availW = Math.max(32, rect.width - pad * 2);
    const availH = Math.max(32, rect.height - pad * 2);

    if (mode === "fit") {
      state.zoom = Math.min(availW / state.contentW, availH / state.contentH);
    } else if (mode === "width") {
      state.zoom = availW / state.contentW;
    } else if (mode === "height") {
      state.zoom = availH / state.contentH;
    } else if (mode === "actual") {
      state.zoom = 1.0;
    }

    state.tx = (rect.width - state.contentW * state.zoom) / 2;
    state.ty = (rect.height - state.contentH * state.zoom) / 2;
    applyTransform();
  };

  const zoomAt = (factor, clientX = null, clientY = null) => {
    const rect = elSingleView.getBoundingClientRect();
    const cx = clientX === null ? rect.width / 2 : clientX - rect.left;
    const cy = clientY === null ? rect.height / 2 : clientY - rect.top;
    const oldZoom = state.zoom;
    const nextZoom = Math.max(0.05, Math.min(64, oldZoom * factor));
    const ratio = nextZoom / oldZoom;
    state.zoomMode = "custom";
    state.tx = cx - (cx - state.tx) * ratio;
    state.ty = cy - (cy - state.ty) * ratio;
    state.zoom = nextZoom;
    applyTransform();
  };

  const isZoomedIn = () => state.zoom > getFitZoom() * 1.03;

  // --- Wireframe viewBox Overlay (v) ---
  const renderWireframe = (svgData) => {
    elWireframeHost.innerHTML = "";
    if (!state.wireframeEnabled || !svgData || !svgData.meta || !svgData.meta.viewBox) {
      elWireframeHost.hidden = true;
      return;
    }
    const [vx, vy, vw, vh] = svgData.meta.viewBox;
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", `${vx} ${vy} ${vw} ${vh}`);
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");

    const addLine = (x1, y1, x2, y2, stroke, dash = "") => {
      const ln = document.createElementNS(ns, "line");
      ln.setAttribute("x1", String(x1));
      ln.setAttribute("y1", String(y1));
      ln.setAttribute("x2", String(x2));
      ln.setAttribute("y2", String(y2));
      ln.setAttribute("stroke", stroke);
      ln.setAttribute("stroke-width", "1");
      ln.setAttribute("vector-effect", "non-scaling-stroke");
      if (dash) ln.setAttribute("stroke-dasharray", dash);
      svg.appendChild(ln);
    };

    // 4x4 subdivision grid
    for (let k = 1; k < 4; k += 1) {
      const gx = vx + (vw * k) / 4;
      const gy = vy + (vh * k) / 4;
      addLine(gx, vy, gx, vy + vh, "rgba(96, 165, 250, 0.35)", "3 4");
      addLine(vx, gy, vx + vw, gy, "rgba(96, 165, 250, 0.35)", "3 4");
    }

    // Origin crosshairs if (0, 0) lies inside viewBox
    if (vx <= 0 && vx + vw >= 0) {
      addLine(0, vy, 0, vy + vh, "rgba(232, 184, 90, 0.7)", "5 3");
    }
    if (vy <= 0 && vy + vh >= 0) {
      addLine(vx, 0, vx + vw, 0, "rgba(232, 184, 90, 0.7)", "5 3");
    }

    // Bounding rectangle
    const rect = document.createElementNS(ns, "rect");
    rect.setAttribute("x", String(vx));
    rect.setAttribute("y", String(vy));
    rect.setAttribute("width", String(vw));
    rect.setAttribute("height", String(vh));
    rect.setAttribute("fill", "none");
    rect.setAttribute("stroke", "#e8b85a");
    rect.setAttribute("stroke-width", "1.5");
    rect.setAttribute("stroke-dasharray", "6 3");
    rect.setAttribute("vector-effect", "non-scaling-stroke");
    svg.appendChild(rect);

    elWireframeHost.appendChild(svg);
    elWireframeHost.hidden = false;
  };

  // --- Single View Preload Ring & Mounting ---
  const ensureRingSlot = async (item) => {
    if (preloadRing.has(item.i)) {
      const entry = preloadRing.get(item.i);
      preloadRing.delete(item.i);
      preloadRing.set(item.i, entry);
      return entry;
    }

    const slotEl = document.createElement("div");
    slotEl.className = "single-slot";
    slotEl.dataset.index = String(item.i);
    elSingleRing.appendChild(slotEl);

    const entry = {
      itemIndex: item.i,
      kind: item.kind,
      slotEl,
      svgData: null,
      naturalW: 800,
      naturalH: 600,
      readyPromise: null,
    };
    preloadRing.set(item.i, entry);

    if (item.kind === "svg") {
      entry.readyPromise = getSvgData(item.i).then(async (svgData) => {
        entry.svgData = svgData;
        if (svgData.meta && svgData.meta.width && svgData.meta.height) {
          entry.naturalW = svgData.meta.width;
          entry.naturalH = svgData.meta.height;
        }
        await mountSvgHost(slotEl, svgData, { pinnedInRing: true });
        return entry;
      });
    } else {
      entry.readyPromise = new Promise((resolve) => {
        const img = document.createElement("img");
        img.className = "raster-img";
        img.decoding = "async";
        img.onload = () => {
          entry.naturalW = img.naturalWidth || 800;
          entry.naturalH = img.naturalHeight || 600;
          resolve(entry);
        };
        img.onerror = () => resolve(entry);
        img.src = route("item", String(item.i));
        slotEl.appendChild(img);
      });
    }

    // Evict LRU entries beyond PRELOAD_CAP
    while (preloadRing.size > PRELOAD_CAP) {
      const oldestKey = preloadRing.keys().next().value;
      if (oldestKey === item.i) break;
      const old = preloadRing.get(oldestKey);
      preloadRing.delete(oldestKey);
      if (old.slotEl.__svxivMeta) {
        old.slotEl.__svxivMeta.pinnedInRing = false;
        mountedHosts.delete(old.slotEl.__svxivMeta);
      }
      old.slotEl.remove();
    }

    await entry.readyPromise;
    return entry;
  };

  const preloadNeighbors = () => {
    if (state.renderMode || state.mode !== "single") return;
    const offsets = [-1, 1, 2];
    for (const delta of offsets) {
      const pos = state.cursor + delta;
      if (pos < 0 || pos >= state.filtered.length) continue;
      const item = state.allItems[state.filtered[pos]];
      if (item && !preloadRing.has(item.i)) {
        ensureRingSlot(item).catch(() => {});
      }
    }
  };

  const renderSplitPane = async (activeEntry, item) => {
    const splitMode = SPLIT_MODES[state.splitIdx];
    const active = splitMode !== "off" && state.mode === "single";
    elSingleView.classList.toggle("split-active", active);
    elSplitSecondary.hidden = !active;
    elSplitHandle.hidden = !active;
    elSplitBadges.hidden = !active;
    elSplitSecondaryContent.innerHTML = "";
    delete elSplitSecondary.dataset.paneTheme;

    if (!active || !item) return;

    updateSplitPosition();

    if (splitMode === "paired") {
      elSplitBadgeLeft.textContent = `SVG: ${item.name}`;
      const pairedUrl = activeEntry.svgData && activeEntry.svgData.pairedUrl;
      if (pairedUrl) {
        elSplitBadgeRight.textContent = "Paired Raster";
        const img = document.createElement("img");
        img.src = pairedUrl;
        elSplitSecondaryContent.appendChild(img);
      } else {
        elSplitBadgeRight.textContent = "No paired raster";
        const msg = document.createElement("div");
        msg.className = "split-missing";
        msg.textContent = "No paired PNG/JPG facsimile found";
        elSplitSecondaryContent.appendChild(msg);
      }
    } else if (splitMode === "dark-light") {
      elSplitBadgeLeft.textContent = `Theme: ${state.theme}`;
      const altTheme = isLightTheme(state.theme) ? "dark" : "light";
      elSplitBadgeRight.textContent = `Theme: ${altTheme}`;
      elSplitSecondary.dataset.paneTheme = altTheme;
      if (item.kind === "svg" && activeEntry.svgData) {
        const host = document.createElement("div");
        host.style.width = "100%";
        host.style.height = "100%";
        elSplitSecondaryContent.appendChild(host);
        await mountSvgHost(host, activeEntry.svgData, { themeOverride: altTheme });
      } else {
        const img = document.createElement("img");
        img.src = route("item", String(item.i));
        elSplitSecondaryContent.appendChild(img);
      }
    } else if (splitMode === "marked") {
      elSplitBadgeLeft.textContent = `Current: ${item.name}`;
      let compareItem = null;
      for (const idx of state.marked) {
        if (idx !== item.i) {
          compareItem = state.allItems[idx];
          break;
        }
      }
      if (!compareItem && state.filtered.length > 1) {
        const nextPos = (state.cursor + 1) % state.filtered.length;
        compareItem = state.allItems[state.filtered[nextPos]];
      }
      if (!compareItem) {
        elSplitBadgeRight.textContent = "No marked item";
        const msg = document.createElement("div");
        msg.className = "split-missing";
        msg.textContent = "Mark another item with 'm' to compare";
        elSplitSecondaryContent.appendChild(msg);
      } else {
        elSplitBadgeRight.textContent = `Compare: ${compareItem.name}`;
        if (compareItem.kind === "svg") {
          const otherSvg = await getSvgData(compareItem.i);
          const host = document.createElement("div");
          host.style.width = "100%";
          host.style.height = "100%";
          elSplitSecondaryContent.appendChild(host);
          await mountSvgHost(host, otherSvg);
        } else {
          const img = document.createElement("img");
          img.src = route("item", String(compareItem.i));
          elSplitSecondaryContent.appendChild(img);
        }
      }
    }
  };

  const waitShadowImages = async (root) => {
    if (!root) return;
    const imgs = root.querySelectorAll("image, img");
    const waits = [];
    for (const node of imgs) {
      if (node.tagName.toLowerCase() === "img") {
        if (!node.complete) {
          waits.push(
            new Promise((r) => {
              node.addEventListener("load", r, { once: true });
              node.addEventListener("error", r, { once: true });
              setTimeout(r, 2000);
            })
          );
        }
      } else {
        // SVG <image href="..."> — preload via Image() to guarantee decode before snapshot
        const href = node.getAttribute("href") || node.getAttribute("xlink:href");
        if (href && !href.startsWith("data:")) {
          waits.push(
            new Promise((r) => {
              const probe = new Image();
              probe.onload = r;
              probe.onerror = r;
              probe.src = href;
              setTimeout(r, 2000);
            })
          );
        }
      }
    }
    if (waits.length) await Promise.all(waits);
  };

  let activeRenderToken = 0;
  const showSingleCurrent = async (resetZoom = true) => {
    const token = ++activeRenderToken;
    const item = currentItem();
    elEmptyState.hidden = Boolean(item);
    if (!item) {
      for (const entry of preloadRing.values()) {
        entry.slotEl.classList.remove("is-active");
      }
      updateStatusBar();
      return;
    }

    try {
      const entry = await ensureRingSlot(item);
      if (token !== activeRenderToken) return;

      for (const [idx, slot] of preloadRing.entries()) {
        slot.slotEl.classList.toggle("is-active", idx === item.i);
      }

      computeStageSize(entry.naturalW, entry.naturalH, item.kind === "svg");
      if (resetZoom) {
        setZoomMode("fit");
      } else {
        applyTransform();
      }
      renderWireframe(entry.svgData);
      await renderSplitPane(entry, item);
      updateStatusBar(entry.svgData);
      updateWindowTitle();
      preloadNeighbors();

      if (state.renderMode) {
        await waitShadowImages(entry.slotEl.shadowRoot || entry.slotEl);
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            bridge({ action: "render_ready" });
          });
        });
      }
    } catch (err) {
      showToast(`Load failed: ${err.message}`);
      if (state.renderMode) {
        bridge({ action: "render_error", error: String(err) });
      }
    }
  };

  // --- Virtualized Thumbnail Grid (-t) ---
  const computeGridMetrics = () => {
    const width = Math.max(160, elGridView.clientWidth || elViewport.clientWidth || 1024);
    const pad = state.tileGap;
    const tileW = state.tileSize;
    const tileH = state.tileSize + 24;
    const cols = Math.max(1, Math.floor((width - pad) / (tileW + pad)));
    const actualTileW = Math.floor((width - pad * (cols + 1)) / cols);
    const rowH = tileH + pad;
    gridState.cols = cols;
    gridState.rowH = rowH;
    gridState.tileW = actualTileW;
    gridState.tileH = tileH;
    const totalRows = Math.ceil(state.filtered.length / cols);
    elGridSpacer.style.height = `${Math.max(0, totalRows * rowH + pad)}px`;
  };

  const pumpTileQueue = () => {
    while (gridState.inflight < 8 && gridState.queue.length > 0) {
      const task = gridState.queue.shift();
      if (task.cancelled) continue;
      gridState.inflight += 1;
      task
        .run()
        .catch(() => {})
        .finally(() => {
          gridState.inflight -= 1;
          pumpTileQueue();
        });
    }
  };

  const clearGridTiles = () => {
    gridState.queue.length = 0;
    for (const rec of gridState.mounted.values()) {
      rec.cancelled = true;
      if (rec.task) rec.task.cancelled = true;
      if (rec.abort) rec.abort.abort();
      if (rec.imgEl) {
        rec.imgEl.onload = null;
        rec.imgEl.onerror = null;
        rec.imgEl.src = "";
        rec.imgEl = null;
      }
      if (rec.idleId && typeof cancelIdleCallback === "function") {
        cancelIdleCallback(rec.idleId);
      }
      if (rec.previewEl && rec.previewEl.__svxivMeta) {
        mountedHosts.delete(rec.previewEl.__svxivMeta);
      }
      rec.el.remove();
    }
    gridState.mounted.clear();
  };

  const mountGridTile = (pos) => {
    const item = state.allItems[state.filtered[pos]];
    if (!item) return;

    const row = Math.floor(pos / gridState.cols);
    const col = pos % gridState.cols;
    const pad = state.tileGap;
    const left = pad + col * (gridState.tileW + pad);
    const top = pad + row * gridState.rowH;

    const tile = document.createElement("div");
    tile.className = "grid-tile";
    if (pos === state.cursor) tile.classList.add("is-selected");
    if (state.marked.has(item.i)) tile.classList.add("is-marked");
    tile.style.left = `${left}px`;
    tile.style.top = `${top}px`;
    tile.style.width = `${gridState.tileW}px`;
    tile.style.height = `${gridState.tileH}px`;

    const preview = document.createElement("div");
    preview.className = "tile-preview";
    const placeholder = document.createElement("div");
    placeholder.className = "tile-placeholder";
    placeholder.textContent = item.kind === "svg" ? "SVG" : "IMG";
    preview.appendChild(placeholder);

    const caption = document.createElement("div");
    caption.className = "tile-caption";
    caption.textContent = item.name;
    caption.title = item.rel;

    tile.appendChild(preview);
    tile.appendChild(caption);
    elGridLayer.appendChild(tile);

    tile.addEventListener("click", () => {
      setGridCursor(pos, false);
    });
    tile.addEventListener("dblclick", () => {
      state.cursor = pos;
      setMode("single");
    });

    const rec = {
      pos,
      itemIndex: item.i,
      el: tile,
      previewEl: preview,
      abort: null,
      imgEl: null,
      idleId: null,
      cancelled: false,
    };
    gridState.mounted.set(pos, rec);

    if (item.kind === "raster") {
      const task = {
        cancelled: false,
        run: () =>
          new Promise((resolve) => {
            if (rec.cancelled) {
              resolve();
              return;
            }
            const img = document.createElement("img");
            img.decoding = "async";
            rec.imgEl = img;
            img.onload = () => {
              if (!rec.cancelled) {
                preview.innerHTML = "";
                preview.appendChild(img);
              }
              resolve();
            };
            img.onerror = () => {
              if (!rec.cancelled) {
                placeholder.textContent = "ERR";
              }
              resolve();
            };
            img.src = route("item", String(item.i));
          }),
      };
      rec.task = task;
      gridState.queue.push(task);
      pumpTileQueue();
      return;
    }

    const heavyBytes = (state.config && state.config.heavySvgBytes) || 358400;
    const isHeavy = item.size > heavyBytes;
    if (isHeavy) {
      placeholder.textContent = `SVG ${(item.size / 1024).toFixed(0)}KB…`;
    }

    const scheduleMount = () => {
      if (rec.cancelled) return;
      const task = {
        cancelled: false,
        run: async () => {
          if (rec.cancelled) return;
          rec.abort = new AbortController();
          const svgData = await getSvgData(item.i, rec.abort.signal);
          if (rec.cancelled) return;
          preview.innerHTML = "";
          await mountSvgHost(preview, svgData, { isTile: true });
        },
      };
      rec.task = task;
      gridState.queue.push(task);
      pumpTileQueue();
    };

    if (isHeavy) {
      if (typeof requestIdleCallback === "function") {
        rec.idleId = requestIdleCallback(scheduleMount, { timeout: 600 });
      } else {
        rec.idleId = setTimeout(scheduleMount, 50);
      }
    } else {
      scheduleMount();
    }
  };

  const renderGridWindow = () => {
    if (state.mode !== "grid") return;
    elEmptyState.hidden = state.filtered.length > 0;
    if (!state.filtered.length) {
      clearGridTiles();
      elGridSpacer.style.height = "0px";
      updateStatusBar();
      return;
    }

    const scrollTop = elGridView.scrollTop;
    const viewH = elGridView.clientHeight || elViewport.clientHeight || 800;
    const startRow = Math.max(0, Math.floor(scrollTop / gridState.rowH) - 1);
    const endRow = Math.ceil((scrollTop + viewH) / gridState.rowH) + 1;
    const startPos = startRow * gridState.cols;
    const endPos = Math.min(state.filtered.length - 1, (endRow + 1) * gridState.cols - 1);

    // Unmount out-of-range tiles
    for (const [pos, rec] of gridState.mounted.entries()) {
      if (pos < startPos || pos > endPos) {
        rec.cancelled = true;
        if (rec.task) rec.task.cancelled = true;
        if (rec.abort) rec.abort.abort();
        if (rec.imgEl) {
          rec.imgEl.onload = null;
          rec.imgEl.onerror = null;
          rec.imgEl.src = "";
          rec.imgEl = null;
        }
        if (rec.idleId && typeof cancelIdleCallback === "function") {
          cancelIdleCallback(rec.idleId);
        }
        if (rec.previewEl && rec.previewEl.__svxivMeta) {
          mountedHosts.delete(rec.previewEl.__svxivMeta);
        }
        rec.el.remove();
        gridState.mounted.delete(pos);
      }
    }

    // Mount visible tiles
    for (let pos = startPos; pos <= endPos; pos += 1) {
      if (!gridState.mounted.has(pos)) {
        mountGridTile(pos);
      }
    }
  };

  const ensureCursorVisibleInGrid = () => {
    if (!state.filtered.length) return;
    const row = Math.floor(state.cursor / gridState.cols);
    const top = state.tileGap + row * gridState.rowH;
    const bottom = top + gridState.tileH + state.tileGap;
    const viewTop = elGridView.scrollTop;
    const viewBottom = viewTop + elGridView.clientHeight;
    if (top < viewTop) {
      elGridView.scrollTop = Math.max(0, top - state.tileGap);
    } else if (bottom > viewBottom) {
      elGridView.scrollTop = bottom - elGridView.clientHeight;
    }
  };

  const setGridCursor = (nextPos, scroll = true) => {
    if (!state.filtered.length) return;
    const clamped = Math.max(0, Math.min(state.filtered.length - 1, nextPos));
    const prevRec = gridState.mounted.get(state.cursor);
    if (prevRec) prevRec.el.classList.remove("is-selected");
    state.cursor = clamped;
    const nextRec = gridState.mounted.get(state.cursor);
    if (nextRec) nextRec.el.classList.add("is-selected");
    if (scroll) {
      ensureCursorVisibleInGrid();
      renderGridWindow();
    }
    updateStatusBar();
    updateWindowTitle();
  };

  const refreshGridMarks = () => {
    for (const rec of gridState.mounted.values()) {
      rec.el.classList.toggle("is-marked", state.marked.has(rec.itemIndex));
    }
  };

  const setMode = (nextMode) => {
    state.mode = nextMode;
    document.body.dataset.mode = nextMode;
    const isGrid = nextMode === "grid";
    elSingleView.hidden = isGrid;
    elGridView.hidden = !isGrid;
    elInspectHud.hidden = isGrid || !state.inspectEnabled;

    if (isGrid) {
      computeGridMetrics();
      clearGridTiles();
      ensureCursorVisibleInGrid();
      renderGridWindow();
      updateStatusBar();
      updateWindowTitle();
    } else {
      clearGridTiles();
      showSingleCurrent(true);
    }
  };

  // --- Fuzzy Filtering (/) ---
  const fuzzyMatch = (haystack, token) => {
    if (haystack.includes(token)) return true;
    let hi = 0;
    for (let ti = 0; ti < token.length; ti += 1) {
      hi = haystack.indexOf(token[ti], hi);
      if (hi === -1) return false;
      hi += 1;
    }
    return true;
  };

  const applyFilter = (query) => {
    state.filterQuery = query;
    const prevItem = currentItem();
    const tokens = query.trim().toLowerCase().split(/\s+/).filter(Boolean);

    if (!tokens.length) {
      state.filtered = state.allItems.map((_, idx) => idx);
      if (prevItem) {
        const keptPos = state.filtered.indexOf(prevItem.i);
        state.cursor = keptPos !== -1 ? keptPos : 0;
      } else {
        state.cursor = 0;
      }
    } else {
      const exact = [];
      const fuzzy = [];
      for (let idx = 0; idx < state.allItems.length; idx += 1) {
        const hay = state.allItems[idx]._lc;
        let allSubstr = true;
        let ok = true;
        for (let t = 0; t < tokens.length; t += 1) {
          if (hay.includes(tokens[t])) continue;
          allSubstr = false;
          if (!fuzzyMatch(hay, tokens[t])) {
            ok = false;
            break;
          }
        }
        if (ok) {
          if (allSubstr) exact.push(idx);
          else fuzzy.push(idx);
        }
      }
      state.filtered = exact.concat(fuzzy);
      state.cursor = 0;
    }

    elFilterCount.textContent = `${state.filtered.length}/${state.allItems.length}`;
    if (state.mode === "grid") {
      computeGridMetrics();
      clearGridTiles();
      elGridView.scrollTop = 0;
      renderGridWindow();
      updateStatusBar();
    } else {
      showSingleCurrent(true);
    }
  };

  const openFilterBar = () => {
    state.filterOpen = true;
    elFilterBar.hidden = false;
    elFilterInput.value = state.filterQuery;
    elFilterCount.textContent = `${state.filtered.length}/${state.allItems.length}`;
    elFilterInput.focus();
    elFilterInput.select();
  };

  const closeFilterBar = (clear = false) => {
    state.filterOpen = false;
    elFilterBar.hidden = true;
    if (clear && state.filterQuery) {
      elFilterInput.value = "";
      applyFilter("");
    }
    elViewport.focus();
  };

  // --- Inspect Hover HUD (d) ---
  const handleInspectMove = (ev) => {
    if (!state.inspectEnabled || state.mode !== "single") return;
    const path = ev.composedPath ? ev.composedPath() : [ev.target];
    let hitEl = null;
    let ownerSvg = null;

    for (const node of path) {
      if (!(node instanceof Element)) continue;
      if (node.tagName.toLowerCase() === "svg") {
        ownerSvg = node;
        break;
      }
      if (!hitEl && node.namespaceURI === "http://www.w3.org/2000/svg") {
        hitEl = node;
      }
    }

    const rows = [];
    if (ownerSvg && typeof ownerSvg.getScreenCTM === "function") {
      const ctm = ownerSvg.getScreenCTM();
      if (ctm) {
        const pt = ownerSvg.createSVGPoint();
        pt.x = ev.clientX;
        pt.y = ev.clientY;
        const svgPt = pt.matrixTransform(ctm.inverse());
        rows.push(["xy", `(${svgPt.x.toFixed(2)}, ${svgPt.y.toFixed(2)})`]);
      }
    }

    if (hitEl) {
      rows.push(["tag", `<${hitEl.tagName}>`]);
      if (hitEl.id) rows.push(["id", hitEl.id]);
      const dataRef = hitEl.getAttribute("data-ref");
      if (dataRef) rows.push(["data-ref", dataRef]);
      const aliases = hitEl.getAttribute("data-aliases");
      if (aliases) rows.push(["aliases", aliases]);
      const dtype = hitEl.getAttribute("data-type") || hitEl.getAttribute("data-category");
      if (dtype) rows.push(["type", dtype]);
      const cls = hitEl.getAttribute("class");
      if (cls) rows.push(["class", cls]);
      const titleNode = hitEl.querySelector("title");
      if (titleNode && titleNode.textContent) {
        rows.push(["title", titleNode.textContent.trim()]);
      }
    } else {
      rows.push(["target", ownerSvg ? "<svg>" : "canvas"]);
    }

    elInspectBody.innerHTML = rows
      .map(([k, v]) => `<span class="k">${escapeHtml(k)}</span><span class="v">${escapeHtml(v)}</span>`)
      .join("");
  };

  const escapeHtml = (s) =>
    String(s)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");

  // --- Status Bar & Window Title ---
  const updateWindowTitle = () => {
    const item = currentItem();
    const base = (state.config && state.config.title) || "svxiv";
    if (!item) {
      bridge({ action: "title", title: `${base} [0/0]` });
      return;
    }
    const mark = state.marked.has(item.i) ? "* " : "";
    bridge({
      action: "title",
      title: `${base} [${state.cursor + 1}/${state.filtered.length}] ${mark}${item.name}`,
    });
  };

  const updateStatusBar = (svgData = null) => {
    elStatusBar.hidden = !state.barVisible || state.renderMode;
    const item = currentItem();
    const total = state.filtered.length;
    elBarIndex.textContent = total ? `${state.cursor + 1}/${total}` : "0/0";

    if (item) {
      elBarName.textContent = item.rel;
      elBarMark.hidden = !state.marked.has(item.i);
      elBarRepoCss.hidden = !item.repoCssId;
      elBarRepoCss.textContent = state.repoCssEnabled ? "repo:on" : "repo:off";
    } else {
      elBarName.textContent = "(empty)";
      elBarMark.hidden = true;
      elBarRepoCss.hidden = true;
    }

    if (state.filterQuery) {
      elBarFilterBadge.hidden = false;
      elBarFilterBadge.textContent = `/${state.filterQuery}`;
    } else {
      elBarFilterBadge.hidden = true;
    }

    const splitMode = SPLIT_MODES[state.splitIdx];
    elBarSplit.hidden = splitMode === "off";
    elBarSplit.textContent = `split:${splitMode}`;

    if (state.hiddenLayers.size > 0) {
      elBarLayers.hidden = false;
      elBarLayers.textContent = `hide:${[...state.hiddenLayers].join(",")}`;
    } else {
      elBarLayers.hidden = true;
    }

    const op = OPACITY_STEPS[state.facsimileIdx];
    elBarOpacity.hidden = op === 1.0;
    elBarOpacity.textContent = `scan:${Math.round(op * 100)}%`;

    const detected = svgData && svgData.profile ? `(${svgData.profile})` : "";
    elBarProfile.textContent = `css:${state.profile}${state.profile === "auto" ? detected : ""}`;
    elBarTheme.textContent = state.theme;
    elBarZoom.textContent =
      state.mode === "grid"
        ? `grid ${state.tileSize}px`
        : state.zoomMode === "fit"
          ? "fit"
          : `${Math.round(state.zoom * 100)}%`;

    if (state.marked.size > 0) {
      elBarMarkedCount.hidden = false;
      elBarMarkedCount.textContent = `★${state.marked.size}`;
    } else {
      elBarMarkedCount.hidden = true;
    }
  };

  // --- Theme / Profile / Reload Helpers ---
  const setTheme = async (themeName) => {
    state.theme = themeName;
    document.documentElement.dataset.theme = themeName;
    document.body.dataset.theme = themeName;
    await refreshAllShadowHosts();
    if (SPLIT_MODES[state.splitIdx] === "dark-light" && state.mode === "single") {
      await showSingleCurrent(false);
    } else {
      updateStatusBar();
    }
  };

  const cycleTheme = (delta) => {
    const idx = state.themes.indexOf(state.theme);
    const next = state.themes[(idx + delta + state.themes.length) % state.themes.length];
    setTheme(next);
  };

  const cycleProfile = async () => {
    const idx = state.profiles.indexOf(state.profile);
    state.profile = state.profiles[(idx + 1) % state.profiles.length];
    await refreshAllShadowHosts();
    const item = currentItem();
    const cached = item ? svgDataCache.get(item.i) : null;
    updateStatusBar(cached);
    showToast(`CSS profile: ${state.profile}`);
  };

  const reloadCurrent = async () => {
    const item = currentItem();
    if (item) {
      svgDataCache.delete(item.i);
      const old = preloadRing.get(item.i);
      if (old) {
        if (old.slotEl.__svxivMeta) {
          old.slotEl.__svxivMeta.pinnedInRing = false;
          mountedHosts.delete(old.slotEl.__svxivMeta);
        }
        old.slotEl.remove();
        preloadRing.delete(item.i);
      }
    }
    bridge({ action: "reload_css" });
    if (state.mode === "single") {
      await showSingleCurrent(false);
    } else {
      clearGridTiles();
      renderGridWindow();
    }
  };

  // --- Navigation & Marking ---
  const stepItem = (delta) => {
    if (!state.filtered.length) return;
    const next = Math.max(0, Math.min(state.filtered.length - 1, state.cursor + delta));
    if (next === state.cursor) return;
    state.cursor = next;
    if (state.mode === "single") {
      showSingleCurrent(true);
    } else {
      setGridCursor(next, true);
    }
  };

  const jumpTo = (pos) => {
    if (!state.filtered.length) return;
    const clamped = Math.max(0, Math.min(state.filtered.length - 1, pos));
    state.cursor = clamped;
    if (state.mode === "single") {
      showSingleCurrent(true);
    } else {
      setGridCursor(clamped, true);
    }
  };

  const jumpMarked = (dir) => {
    if (!state.marked.size || !state.filtered.length) return;
    const n = state.filtered.length;
    for (let step = 1; step <= n; step += 1) {
      const pos = (state.cursor + dir * step + n) % n;
      if (state.marked.has(state.filtered[pos])) {
        jumpTo(pos);
        return;
      }
    }
  };

  const toggleMark = () => {
    const item = currentItem();
    if (!item) return;
    if (state.marked.has(item.i)) {
      state.marked.delete(item.i);
    } else {
      state.marked.add(item.i);
    }
    syncMarksToHost();
    if (state.mode === "grid") {
      refreshGridMarks();
    }
    updateStatusBar();
    updateWindowTitle();
  };

  const invertMarks = () => {
    for (const idx of state.filtered) {
      if (state.marked.has(idx)) state.marked.delete(idx);
      else state.marked.add(idx);
    }
    syncMarksToHost();
    if (state.mode === "grid") refreshGridMarks();
    updateStatusBar();
    updateWindowTitle();
  };

  const clearMarks = () => {
    state.marked.clear();
    syncMarksToHost();
    if (state.mode === "grid") refreshGridMarks();
    updateStatusBar();
    updateWindowTitle();
  };

  const selectedOrCurrentPaths = () => {
    const marked = getMarkedPaths();
    if (marked.length) return marked;
    const item = currentItem();
    return item ? [item.path] : [];
  };

  // --- Chord Helpers ---
  const setChord = (mode) => {
    state.chord = mode;
    if (!mode) {
      elChordBanner.hidden = true;
      return;
    }
    if (mode === "layer") {
      const chips = LAYER_KEYS.map((l) => {
        const off = state.hiddenLayers.has(l.id) ? "off" : "on";
        return `${l.key}:${l.label}(${off})`;
      }).join("  ");
      elChordBanner.textContent = `LAYER  ${chips}  0:reset`;
    } else if (mode === "ctrlx") {
      elChordBanner.textContent = "C-x <key>  (dispatch to external key-handler, Esc cancels)";
    }
    elChordBanner.hidden = false;
  };

  // --- Keyboard Dispatcher ---
  const onKeyDown = (ev) => {
    if (state.renderMode) return;

    // Filter input active
    if (state.filterOpen) {
      if (ev.key === "Enter") {
        ev.preventDefault();
        closeFilterBar(false);
      } else if (ev.key === "Escape") {
        ev.preventDefault();
        closeFilterBar(true);
      }
      return;
    }

    // Help overlay active
    if (!elHelpOverlay.hidden) {
      if (ev.key === "?" || ev.key === "Escape" || ev.key === "q") {
        ev.preventDefault();
        elHelpOverlay.hidden = true;
      }
      return;
    }

    // Active chord: Ctrl+x <key>
    if (state.chord === "ctrlx") {
      ev.preventDefault();
      if (ev.key === "Escape") {
        setChord(null);
        return;
      }
      if (["Control", "Shift", "Alt", "Meta"].includes(ev.key)) return;
      const keyToken = ev.key;
      setChord(null);
      const paths = selectedOrCurrentPaths();
      if (paths.length) {
        bridge({ action: "key_handler", key: keyToken, paths });
      }
      return;
    }

    // Active chord: L then 1-6 (or 0 to reset)
    if (state.chord === "layer") {
      ev.preventDefault();
      if (ev.key === "Escape") {
        setChord(null);
        return;
      }
      if (ev.key === "0") {
        state.hiddenLayers.clear();
        rebuildOverrideSheet();
        updateStatusBar();
        setChord(null);
        showToast("All SVG layers visible");
        return;
      }
      const found = LAYER_KEYS.find((l) => l.key === ev.key);
      if (found) {
        if (state.hiddenLayers.has(found.id)) state.hiddenLayers.delete(found.id);
        else state.hiddenLayers.add(found.id);
        rebuildOverrideSheet();
        updateStatusBar();
        setChord(null);
        showToast(`${found.label}: ${state.hiddenLayers.has(found.id) ? "hidden" : "visible"}`);
      } else {
        setChord(null);
      }
      return;
    }

    // Numeric prefix accumulation for <N>g
    if (!ev.ctrlKey && !ev.altKey && !ev.metaKey && /^[0-9]$/.test(ev.key)) {
      ev.preventDefault();
      state.numPrefix = (state.numPrefix + ev.key).slice(-7);
      return;
    }

    // Ctrl combinations
    if (ev.ctrlKey && !ev.altKey && !ev.metaKey) {
      if (ev.key === "n") {
        ev.preventDefault();
        jumpMarked(1);
        return;
      }
      if (ev.key === "p") {
        ev.preventDefault();
        jumpMarked(-1);
        return;
      }
      if (ev.key === "x") {
        ev.preventDefault();
        setChord("ctrlx");
        return;
      }
    }

    const key = ev.key;
    const prefixNum = state.numPrefix ? parseInt(state.numPrefix, 10) : null;
    if (key !== "g") state.numPrefix = "";

    switch (key) {
      case "q":
        ev.preventDefault();
        bridge({ action: "quit", marked: getMarkedPaths() });
        return;
      case "Escape":
        if (state.filterQuery) {
          ev.preventDefault();
          applyFilter("");
          showToast("Filter cleared");
        }
        return;
      case "Enter":
        ev.preventDefault();
        setMode(state.mode === "grid" ? "single" : "grid");
        return;
      case "?":
        ev.preventDefault();
        elHelpOverlay.hidden = !elHelpOverlay.hidden;
        return;
      case "/":
        ev.preventDefault();
        openFilterBar();
        return;
      case " ":
      case "n":
        ev.preventDefault();
        stepItem(1);
        return;
      case "Backspace":
      case "p":
        ev.preventDefault();
        stepItem(-1);
        return;
      case "g":
        ev.preventDefault();
        state.numPrefix = "";
        jumpTo(prefixNum !== null ? prefixNum - 1 : 0);
        return;
      case "G":
        ev.preventDefault();
        jumpTo(state.filtered.length - 1);
        return;
      case "h":
      case "ArrowLeft":
        ev.preventDefault();
        if (state.mode === "grid") setGridCursor(state.cursor - 1, true);
        else if (isZoomedIn()) {
          state.tx += 80;
          applyTransform();
        } else stepItem(-1);
        return;
      case "l":
      case "ArrowRight":
        ev.preventDefault();
        if (state.mode === "grid") setGridCursor(state.cursor + 1, true);
        else if (isZoomedIn()) {
          state.tx -= 80;
          applyTransform();
        } else stepItem(1);
        return;
      case "j":
      case "ArrowDown":
        ev.preventDefault();
        if (state.mode === "grid") setGridCursor(state.cursor + gridState.cols, true);
        else if (isZoomedIn()) {
          state.ty -= 80;
          applyTransform();
        }
        return;
      case "k":
      case "ArrowUp":
        ev.preventDefault();
        if (state.mode === "grid") setGridCursor(state.cursor - gridState.cols, true);
        else if (isZoomedIn()) {
          state.ty += 80;
          applyTransform();
        }
        return;
      case "PageDown":
        ev.preventDefault();
        if (state.mode === "grid") setGridCursor(state.cursor + gridState.cols * 4, true);
        else stepItem(10);
        return;
      case "PageUp":
        ev.preventDefault();
        if (state.mode === "grid") setGridCursor(state.cursor - gridState.cols * 4, true);
        else stepItem(-10);
        return;
      case "m":
        ev.preventDefault();
        toggleMark();
        return;
      case "M":
        ev.preventDefault();
        invertMarks();
        return;
      case "u":
        ev.preventDefault();
        clearMarks();
        return;
      case "+":
        ev.preventDefault();
        if (state.mode === "single") zoomAt(1.25);
        return;
      case "-":
        ev.preventDefault();
        if (state.mode === "single") zoomAt(0.8);
        return;
      case "=":
        ev.preventDefault();
        if (state.mode === "single") setZoomMode("actual");
        return;
      case "w":
        ev.preventDefault();
        if (state.mode === "single") setZoomMode("fit");
        return;
      case "W":
        ev.preventDefault();
        if (state.mode === "single") setZoomMode("width");
        return;
      case "e":
        ev.preventDefault();
        if (state.mode === "single") setZoomMode("height");
        return;
      case "t":
        ev.preventDefault();
        cycleTheme(1);
        return;
      case "T":
        ev.preventDefault();
        cycleTheme(-1);
        return;
      case "c":
        ev.preventDefault();
        cycleProfile();
        return;
      case "C":
        ev.preventDefault();
        state.repoCssEnabled = !state.repoCssEnabled;
        refreshAllShadowHosts();
        updateStatusBar();
        showToast(`Repo custom.css: ${state.repoCssEnabled ? "enabled" : "disabled"}`);
        return;
      case "o":
        ev.preventDefault();
        state.facsimileIdx = (state.facsimileIdx + 1) % OPACITY_STEPS.length;
        rebuildOverrideSheet();
        updateStatusBar();
        showToast(`Facsimile opacity: ${Math.round(OPACITY_STEPS[state.facsimileIdx] * 100)}%`);
        return;
      case "L":
        ev.preventDefault();
        setChord("layer");
        return;
      case "d":
        ev.preventDefault();
        state.inspectEnabled = !state.inspectEnabled;
        elInspectHud.hidden = !state.inspectEnabled || state.mode !== "single";
        showToast(`Inspect HUD: ${state.inspectEnabled ? "on" : "off"}`);
        return;
      case "s":
        ev.preventDefault();
        state.splitIdx = (state.splitIdx + 1) % SPLIT_MODES.length;
        updateStatusBar();
        if (state.mode === "single") {
          showSingleCurrent(false);
        }
        showToast(`Split compare: ${SPLIT_MODES[state.splitIdx]}`);
        return;
      case "v":
        ev.preventDefault();
        state.wireframeEnabled = !state.wireframeEnabled;
        if (state.mode === "single") {
          const item = currentItem();
          renderWireframe(item ? svgDataCache.get(item.i) : null);
        }
        showToast(`viewBox wireframe: ${state.wireframeEnabled ? "on" : "off"}`);
        return;
      case "f":
        ev.preventDefault();
        bridge({ action: "fullscreen" });
        return;
      case "b":
        ev.preventDefault();
        state.barVisible = !state.barVisible;
        updateStatusBar();
        if (state.mode === "single" && state.zoomMode === "fit") setZoomMode("fit");
        return;
      case "r":
        ev.preventDefault();
        reloadCurrent();
        return;
      case "P":
        ev.preventDefault();
        {
          const paths = selectedOrCurrentPaths();
          if (paths.length) bridge({ action: "pin_focus", paths });
        }
        return;
      case "[":
        ev.preventDefault();
        if (state.mode === "grid") {
          state.tileSize = Math.max(96, state.tileSize - 32);
          computeGridMetrics();
          clearGridTiles();
          renderGridWindow();
          updateStatusBar();
        } else if (SPLIT_MODES[state.splitIdx] !== "off") {
          state.splitRatio = Math.max(0.05, state.splitRatio - 0.05);
          updateSplitPosition();
        }
        return;
      case "]":
        ev.preventDefault();
        if (state.mode === "grid") {
          state.tileSize = Math.min(480, state.tileSize + 32);
          computeGridMetrics();
          clearGridTiles();
          renderGridWindow();
          updateStatusBar();
        } else if (SPLIT_MODES[state.splitIdx] !== "off") {
          state.splitRatio = Math.min(0.95, state.splitRatio + 0.05);
          updateSplitPosition();
        }
        return;
      default:
        return;
    }
  };

  // --- Mouse Pan / Wheel Zoom / Split Drag ---
  let dragPan = null;
  let dragSplit = false;

  elSingleView.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0 || ev.target.closest("#split-handle")) return;
    dragPan = { x: ev.clientX, y: ev.clientY, tx: state.tx, ty: state.ty };
    elSingleView.classList.add("is-dragging");
  });

  elSplitHandle.addEventListener("pointerdown", (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    dragSplit = true;
  });

  window.addEventListener("pointermove", (ev) => {
    if (dragSplit) {
      const rect = elSingleView.getBoundingClientRect();
      state.splitRatio = Math.max(0.02, Math.min(0.98, (ev.clientX - rect.left) / rect.width));
      updateSplitPosition();
      return;
    }
    if (dragPan) {
      state.zoomMode = "custom";
      state.tx = dragPan.tx + (ev.clientX - dragPan.x);
      state.ty = dragPan.ty + (ev.clientY - dragPan.y);
      applyTransform();
      return;
    }
    handleInspectMove(ev);
  });

  window.addEventListener("pointerup", () => {
    dragPan = null;
    dragSplit = false;
    elSingleView.classList.remove("is-dragging");
  });

  elSingleView.addEventListener(
    "wheel",
    (ev) => {
      ev.preventDefault();
      const factor = ev.deltaY < 0 ? 1.15 : 1 / 1.15;
      zoomAt(factor, ev.clientX, ev.clientY);
    },
    { passive: false }
  );

  elGridView.addEventListener("scroll", () => {
    if (gridState.rafPending) return;
    gridState.rafPending = true;
    requestAnimationFrame(() => {
      gridState.rafPending = false;
      renderGridWindow();
    });
  });

  elFilterInput.addEventListener("input", () => {
    applyFilter(elFilterInput.value);
  });

  window.addEventListener("keydown", onKeyDown);
  window.addEventListener("resize", () => {
    if (state.mode === "grid") {
      computeGridMetrics();
      clearGridTiles();
      renderGridWindow();
    } else if (state.zoomMode === "fit" || state.zoomMode === "width" || state.zoomMode === "height") {
      setZoomMode(state.zoomMode);
    }
  });

  // --- Live Push Hooks Called from Native Python Host ---
  window.__svxivPushCss = (updates) => {
    let changed = false;
    for (const [channel, cssText] of Object.entries(updates || {})) {
      if (channel === "user") {
        sheets.user.replaceSync(cssText || "");
        changed = true;
      } else if (channel.startsWith("repo:")) {
        const cid = channel.slice(5);
        const sheet = sheets.repos.get(cid) || new CSSStyleSheet();
        sheet.replaceSync(cssText || "");
        sheets.repos.set(cid, sheet);
        changed = true;
      } else if (channel.startsWith("profile:")) {
        const prof = channel.slice(8);
        const sheet = sheets.profiles.get(prof) || new CSSStyleSheet();
        sheet.replaceSync(cssText || "");
        sheets.profiles.set(prof, sheet);
        changed = true;
      }
    }
    if (changed) {
      showToast("Live CSS updated", 1400);
    }
  };

  window.__svxivToast = (msg) => showToast(msg);
  window.__svxivReloadCurrent = () => reloadCurrent();

  // --- Bootstrap ---
  const init = async () => {
    const [bootstrap, baseCss, userCss] = await Promise.all([
      fetchJson(route("list")),
      fetchText(route("css", "base")),
      fetchText(route("css", "user")),
    ]);

    sheets.base.replaceSync(baseCss);
    sheets.user.replaceSync(userCss);

    state.renderMode = Boolean(bootstrap.renderMode);
    state.config = bootstrap.config || {};
    state.themes = bootstrap.themes || state.themes;
    state.profiles = bootstrap.profiles || state.profiles;
    state.theme = state.config.theme || "dark";
    state.profile = state.config.profile || "auto";
    state.barVisible = !state.config.hideBar;
    state.cursor = state.config.startIndex || 0;

    state.allItems = (bootstrap.items || []).map((it) => ({
      ...it,
      _lc: `${it.name} ${it.rel}`.toLowerCase(),
    }));
    state.filtered = state.allItems.map((_, idx) => idx);

    document.documentElement.dataset.theme = state.theme;
    document.body.dataset.theme = state.theme;

    await ensureThemeSheet(state.theme);
    rebuildOverrideSheet();

    const startMode = state.config.thumbnailMode && !state.renderMode ? "grid" : "single";
    setMode(startMode);
    elViewport.focus();
    bridge({ action: "ready", count: state.allItems.length });
  };

  init().catch((err) => {
    elBarName.textContent = `Init error: ${err.message}`;
    if (state.renderMode) {
      bridge({ action: "render_error", error: String(err) });
    }
  });
})();
