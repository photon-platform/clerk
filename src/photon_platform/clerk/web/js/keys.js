/** Ranger-aligned keyboard dispatcher, leader chords, clamped scrolling, and list motion. */

import {
  state,
  hooks,
  apiGet,
  basename,
  parentPath,
  clampIndex,
  toggleFullscreen,
  showToast,
  copyTextToClipboard,
  spawnNewClerkWindow,
} from "./state.js";
import { cycleSvgTheme } from "./svg.js";
import {
  activeTab,
  saveTabs,
  addNewTab,
  switchTab,
  cycleTab,
  closeTab,
  restoreClosedTab,
  navigateTo,
  navigateHistory,
  setMode,
  renderChrome,
  toggleMark,
  getSelectedPathsForOp,
} from "./tabs.js";
import {
  openExternal,
  setClipboard,
  pasteClipboard,
  clearFileClipboard,
  launchActiveRepoSite,
  launchActiveRepoFolio,
} from "./actions.js";
import {
  closeAllModals,
  promptRename,
  promptCreate,
  promptTrash,
  promptPinFocus,
  promptAddBookmark,
  openPalette,
  cyclePaletteGroup,
  getFilteredPalette,
  renderPaletteList,
  executePaletteSelection,
  openJumpModal,
  openQuickFinder,
  renderQuickFinderList,
  executeQuickFinderSelection,
  openGrepModal,
  renderGrepList,
  executeGrepMatch,
  openWithModal,
  renderOpenWithList,
  executeOpenWithOption,
  executeOpenWithCustom,
} from "./modals.js";
import {
  loadMillerView,
  getFilteredMillerItems,
  renderMillerColumns,
  openMillerEntry,
  renderMillerPreview,
  setMillerSort,
  computeMillerDirSizes,
} from "./views/miller.js";
import {
  getFilteredGalleryItems,
  galleryColumnCount,
  syncGalleryTileMarks,
  updateGallerySelection,
  setGalleryView,
  toggleGalleryView,
  setGalleryZoom,
  openGalleryInSvxiv,
  renderGalleryStage,
  renderGalleryGrid,
} from "./views/gallery.js";
import { filterOrgRepos, renderOrgDashboard } from "./views/dashboard.js";
import { renderTodosList } from "./views/todos.js";

// ---- Keyboard Dispatcher (Ranger-Aligned + Clerk Leader Chords) ----
export const CHORD_HINTS = {
  ",": ", → d:Docs · g:Git · c:Code · m:Media/Studio · s:System · ,:Smart Hub",
  w: "w → d:Dashboard · f:Files · i:Gallery · g:Git · t:Todos · w:Website · v:Folio · n:New Window",
  g: "g → g:Top · n:New Tab · t/T:Tab · c:Close · h:~ · p:PROJECTS · /:Root · .:.photon · G/P/H/W/A:Orgs",
  o: "o → n:Name · s:Size · m:Mtime · e:Ext · r:Reverse · f:Facsimile",
  y: "y → y:Copy · p:Copy Path · d:Copy Dir · n:Copy Name",
  d: "d → d:Cut · D:Trash · c:Dir Sizes",
  p: "p → p:Paste",
  u: "u → v:Unmark All · d/y:Clear Clipboard · q:Restore Tab",
  c: "c → w:Rename",
  m: "m → k:New Folder/File · b:Save Bookmark",
  z: "z → h:Hidden · _:Flatten · 0:Unflatten · z:Toggle Flatten",
};

export function clearChord() {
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

export function startChord(prefix) {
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


export function toggleHiddenFiles() {
  const tab = activeTab();
  if (tab.mode !== "files") return;
  tab.showHidden = !tab.showHidden;
  saveTabs();
  loadMillerView();
  showToast(tab.showHidden ? "Hidden files: shown" : "Hidden files: hidden", { ttl: 1500 });
}

export function setFlattenMode(val) {
  const tab = activeTab();
  if (tab.mode !== "files") return;
  tab.flatten = Boolean(val);
  loadMillerView();
  showToast(tab.flatten ? "Flatten: ON" : "Flatten: OFF", { ttl: 1500 });
}


export function invertAllMarks() {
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

export function clearAllMarks() {
  const tab = activeTab();
  tab.marked = [];
  if (tab.mode === "files") renderMillerColumns();
  else if (tab.mode === "gallery") renderGalleryGrid();
  renderChrome(state.inspectData?.context || state.listData?.context);
  showToast("Cleared marks", { ttl: 1400 });
}

export function openFilterBar() {
  const tab = activeTab();
  const fbar = document.getElementById("filter-bar");
  fbar.hidden = false;
  const fin = document.getElementById("filter-input");
  fin.value = tab.filter;
  fin.focus();
  fin.select();
}

export function handleChordSecondKey(prefix, e) {
  const tab = activeTab();
  clearChord();
  e.preventDefault();

  if (prefix === ",") {
    const map = { d: "docs", g: "git", c: "code", m: "media", s: "system" };
    if (e.key === ",") {
      openPalette({ group: "smart", mnemonicMode: false });
    } else if (map[e.key]) {
      openPalette({ group: map[e.key], mnemonicMode: true });
    } else if (e.key === "a") {
      openPalette({ group: "all", mnemonicMode: false });
    } else {
      showToast(`Unknown action popup: ,${e.key} (d/g/c/m/s/a/,)`, { ttl: 1800 });
    }
    return;
  }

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

  if (prefix === "o") {
    if (e.key === "n") setMillerSort("natural");
    else if (e.key === "s") setMillerSort("size");
    else if (e.key === "m") setMillerSort("mtime");
    else if (e.key === "e") setMillerSort("ext");
    else if (e.key === "r") setMillerSort(null, { toggleReverse: true });
    else if (e.key === "f") {
      if (tab.mode === "files" && state.previewData?.kind === "svg") {
        state.showFacsimile = !state.showFacsimile;
        renderMillerPreview(document.getElementById("col-preview"), state.previewData);
      } else if (tab.mode === "gallery" && tab.galleryView === "single") {
        state.showFacsimile = !state.showFacsimile;
        renderGalleryStage();
      }
    }
    return;
  }

  if (prefix === "d") {
    if (e.key === "d" && tab.mode === "files") setClipboard("cut");
    else if (e.key === "D" && tab.mode === "files") promptTrash();
    else if (e.key === "c" && tab.mode === "files") computeMillerDirSizes();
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
    else if (e.key === "b") promptAddBookmark();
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

export function handleKeydown(e) {
  const activeEl = document.activeElement;
  const tag = activeEl?.tagName;
  const inInput =
    (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") &&
    !activeEl.closest?.("[hidden]");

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

  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "k") {
    e.preventDefault();
    clearChord();
    openQuickFinder();
    return;
  }

  if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "f") {
    e.preventDefault();
    clearChord();
    openGrepModal();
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
    const activeEl = document.activeElement;
    const inInspector = Boolean(activeEl?.closest?.("#palette-inspector"));
    const searchEl = document.getElementById("palette-input");
    const searchEmpty = !(searchEl?.value || "").trim();

    if (e.key === "Tab" && !inInspector) {
      e.preventDefault();
      state.paletteMnemonicMode = false;
      cyclePaletteGroup(e.shiftKey ? -1 : 1);
      return;
    }
    if (e.key === "ArrowDown" || (e.ctrlKey && e.key.toLowerCase() === "n")) {
      e.preventDefault();
      state.paletteIndex = clampIndex(state.paletteIndex + 1, items.length);
      renderPaletteList();
      return;
    }
    if (e.key === "ArrowUp" || (e.ctrlKey && e.key.toLowerCase() === "p")) {
      e.preventDefault();
      state.paletteIndex = clampIndex(state.paletteIndex - 1, items.length);
      renderPaletteList();
      return;
    }
    if (e.key === "Enter" && (e.altKey || e.ctrlKey || activeEl?.tagName !== "TEXTAREA")) {
      e.preventDefault();
      executePaletteSelection(items[state.paletteIndex], {
        forceDryRun: e.altKey ? true : null,
        fromForm: inInspector || e.ctrlKey,
      });
      return;
    }
    if (
      state.paletteMnemonicMode &&
      activeEl === searchEl &&
      searchEmpty &&
      !e.ctrlKey &&
      !e.metaKey &&
      !e.altKey &&
      e.key.length === 1
    ) {
      if (e.key === "/") {
        e.preventDefault();
        state.paletteMnemonicMode = false;
        renderPaletteList();
        return;
      }
      const matchIdx = items.findIndex((a) => a.mnemonic === e.key);
      if (matchIdx >= 0) {
        e.preventDefault();
        state.paletteIndex = matchIdx;
        state.paletteMnemonicMode = false;
        renderPaletteList();
        executePaletteSelection(items[matchIdx], { fromForm: false });
        return;
      }
      // Fall through to normal typing in search box
      state.paletteMnemonicMode = false;
    }
    return;
  }

  if (state.modalOpen === "quick_find") {
    const items = state.quickItems || [];
    if (e.key === "ArrowDown" || (e.ctrlKey && e.key.toLowerCase() === "n")) {
      e.preventDefault();
      state.quickIndex = clampIndex(state.quickIndex + 1, items.length);
      renderQuickFinderList();
    } else if (e.key === "ArrowUp" || (e.ctrlKey && e.key.toLowerCase() === "p")) {
      e.preventDefault();
      state.quickIndex = clampIndex(state.quickIndex - 1, items.length);
      renderQuickFinderList();
    } else if (e.key === "Enter") {
      e.preventDefault();
      executeQuickFinderSelection(items[state.quickIndex], { openFiles: e.shiftKey });
    }
    return;
  }

  if (state.modalOpen === "grep") {
    const matches = state.grepMatches || [];
    if (e.key === "ArrowDown") {
      e.preventDefault();
      state.grepIndex = clampIndex(state.grepIndex + 1, matches.length);
      renderGrepList();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      state.grepIndex = clampIndex(state.grepIndex - 1, matches.length);
      renderGrepList();
    } else if (e.key === "Enter" && matches.length > 0) {
      e.preventDefault();
      executeGrepMatch(matches[state.grepIndex]);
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
      hooks.loadCurrentView?.({ refresh: true });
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

  // Prefix chords (Ranger + Clerk 'w' leader); keep direct 'o' facsimile toggle in Gallery Stage
  if (
    Object.prototype.hasOwnProperty.call(CHORD_HINTS, e.key) &&
    !(e.key === "o" && activeTab().mode === "gallery" && activeTab().galleryView === "single")
  ) {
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
    case "@":
      e.preventDefault();
      navigateToRepoHome();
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
      hooks.loadCurrentView?.({ refresh: true });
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

export async function navigateToRepoHome() {
  const tab = activeTab();
  if (state.modalOpen) closeAllModals();
  let repoRoot = null;
  if (state.listData?.path === tab.path && state.listData?.context?.project_root) {
    repoRoot = state.listData.context.project_root;
  } else if (state.inspectData?.context?.path === tab.path && state.inspectData?.context?.project_root) {
    repoRoot = state.inspectData.context.project_root;
  } else if (
    state.inspectData?.repo?.path &&
    (tab.path === state.inspectData.repo.path || tab.path.startsWith(`${state.inspectData.repo.path}/`))
  ) {
    repoRoot = state.inspectData.repo.path;
  } else {
    try {
      const res = await apiGet(`/api/inspect?path=${encodeURIComponent(tab.path)}`);
      repoRoot = res?.context?.project_root || res?.repo?.path || null;
    } catch {
      repoRoot = null;
    }
  }
  if (!repoRoot) {
    showToast("Not inside a repository", { ttl: 1800 });
    return;
  }
  if (tab.path === repoRoot && tab.mode === "dashboard") {
    showToast(`Already at repo home: ${basename(repoRoot)}`, { ttl: 1500 });
    return;
  }
  navigateTo(repoRoot, { mode: "dashboard" });
}

export async function navigateSibling(delta) {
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

export function activeExplorerNavList() {
  const tab = activeTab();
  if (tab.mode === "dashboard") {
    return (
      document.getElementById("src-nav-list") ||
      document.getElementById("doc-nav-list") ||
      document.getElementById("res-nav-list")
    );
  }
  if (tab.mode === "git") return document.getElementById("git-nav-list");
  if (tab.mode === "todos") return document.getElementById("todos-nav-list");
  return null;
}

export function fullPageStep() {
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

export function halfPageStep() {
  return Math.max(4, Math.floor(fullPageStep() / 2));
}


export function selectExplorerNavIndex(nav, nextIdx) {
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

export function jumpSelection(where) {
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

export function moveSelection(delta) {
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

export function activateSelection() {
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

export function markSelection() {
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

export function applyLocalFilter() {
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
