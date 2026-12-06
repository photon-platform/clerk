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
  recordRecentAction,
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
  const active = document.activeElement;
  if (active && active !== document.body && active.closest?.(".modal-backdrop")) {
    active.blur?.();
  }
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

// ---- Smart Hierarchical Command Hub Modal ----
const PALETTE_GROUP_LABELS = {
  smart: "★ Smart",
  docs: "Docs & Publish",
  git: "Git & Release",
  code: "Code & Quality",
  media: "Media & Studio",
  system: "System & Files",
  all: "All",
};

const PALETTE_GROUP_ORDER = ["smart", "docs", "git", "code", "media", "system", "all"];

const PROMINENCE_RANK = { primary: 0, secondary: 1, palette_only: 2 };

function sortDomainActions(actions) {
  return [...actions].sort((a, b) => {
    if (Boolean(a.danger) !== Boolean(b.danger)) return a.danger ? 1 : -1;
    const pa = PROMINENCE_RANK[a.prominence] ?? 1;
    const pb = PROMINENCE_RANK[b.prominence] ?? 1;
    if (pa !== pb) return pa - pb;
    return a.title.localeCompare(b.title);
  });
}

function defaultGroupForAction(a) {
  return a.group || "system";
}

export function getAvailablePaletteTabs() {
  const counts = {};
  (state.paletteActions || []).forEach((a) => {
    const g = defaultGroupForAction(a);
    counts[g] = (counts[g] || 0) + 1;
  });
  const tabs = [{ id: "smart", label: "★ Smart", count: null, key: "," }];
  (state.paletteGroups || []).forEach((g) => {
    if (g.count > 0) {
      tabs.push({ id: g.id, label: g.short || g.label, count: g.count, key: g.key || "" });
    }
  });
  if (tabs.length === 1) {
    ["docs", "git", "code", "media", "system"].forEach((gid) => {
      if (counts[gid]) tabs.push({ id: gid, label: PALETTE_GROUP_LABELS[gid], count: counts[gid], key: gid[0] });
    });
  }
  tabs.push({ id: "all", label: "All", count: (state.paletteActions || []).length, key: "" });
  return tabs;
}

export function setPaletteGroup(group) {
  state.paletteGroup = group || "smart";
  state.paletteIndex = 0;
  renderPaletteTabs();
  renderPaletteList();
}

export function cyclePaletteGroup(delta = 1) {
  const tabs = getAvailablePaletteTabs();
  if (!tabs.length) return;
  const idx = Math.max(0, tabs.findIndex((t) => t.id === state.paletteGroup));
  const next = tabs[(idx + delta + tabs.length) % tabs.length];
  setPaletteGroup(next.id);
}

export async function openPalette({
  group = "smart",
  actionId = null,
  prefillParams = null,
  mnemonicMode = false,
} = {}) {
  state.modalOpen = "palette";
  state.paletteGroup = group || "smart";
  state.paletteMnemonicMode = Boolean(mnemonicMode);
  state.palettePrefill = prefillParams || null;

  const tab = activeTab();
  document.getElementById("palette-modal").hidden = false;
  const input = document.getElementById("palette-input");
  input.value = "";
  const ctxPill = document.getElementById("palette-context-pill");
  if (ctxPill) ctxPill.textContent = `${basename(tab.path)}`;
  input.focus();

  const data = await apiGet(`/api/actions?path=${encodeURIComponent(tab.path)}&include_interactive=true`);
  state.paletteActions = data.actions || [];
  state.paletteGroups = data.groups || [];
  state.paletteRecommendedIds = data.recommended_ids || [];
  if (ctxPill) {
    ctxPill.textContent = `${basename(data.path || tab.path)} · ${data.level || "context"}${data.archetype ? ` (${data.archetype})` : ""}`;
  }

  if (actionId) {
    const target = state.paletteActions.find((a) => a.id === actionId);
    if (target) {
      state.paletteGroup = defaultGroupForAction(target);
      renderPaletteTabs();
      const items = getFilteredPalette();
      const idx = items.findIndex((a) => a.id === actionId);
      state.paletteIndex = idx >= 0 ? idx : 0;
      renderPaletteList();
      // Immediately focus first required or editable parameter field
      const firstField = document.querySelector("#palette-form [data-required='1'], #palette-form input, #palette-form select");
      if (firstField) {
        firstField.focus();
        firstField.select?.();
      }
      return;
    }
  }

  // Fallback to "all" if requested group has no actions in this context
  if (state.paletteGroup !== "smart" && state.paletteGroup !== "all") {
    const hasGroup = state.paletteActions.some((a) => defaultGroupForAction(a) === state.paletteGroup);
    if (!hasGroup) state.paletteGroup = "smart";
  }

  state.paletteIndex = 0;
  renderPaletteTabs();
  renderPaletteList();
}

export function getPaletteSections() {
  const input = document.getElementById("palette-input");
  const q = (input?.value || "").trim().toLowerCase();
  const actions = state.paletteActions || [];

  // Live search always spans all available actions, ranked by match quality
  if (q) {
    const matches = actions
      .map((a) => {
        const idL = a.id.toLowerCase();
        const titleL = a.title.toLowerCase();
        const descL = (a.description || "").toLowerCase();
        const grpL = defaultGroupForAction(a).toLowerCase();
        const catL = (a.category || "").toLowerCase();
        let score = 0;
        if (titleL.startsWith(q) || idL.startsWith(q)) score = 100;
        else if (titleL.includes(q) || idL.includes(q)) score = 70;
        else if (grpL.includes(q) || catL.includes(q)) score = 50;
        else if (descL.includes(q)) score = 30;
        return score > 0 ? { action: a, score } : null;
      })
      .filter(Boolean)
      .sort((a, b) => b.score - a.score || a.action.title.localeCompare(b.action.title))
      .map((x) => x.action);
    return matches.length ? [{ title: `Matches (${matches.length})`, items: matches }] : [];
  }

  const group = state.paletteGroup || "smart";
  const byId = new Map(actions.map((a) => [a.id, a]));

  if (group === "smart") {
    const sections = [];
    const seen = new Set();
    const recItems = (state.paletteRecommendedIds || [])
      .map((id) => byId.get(id))
      .filter((a) => a && !seen.has(a.id));
    recItems.forEach((a) => seen.add(a.id));
    if (recItems.length) {
      sections.push({ title: "Recommended for this context", items: recItems });
    }

    const recentItems = (state.recentActions || [])
      .map((id) => byId.get(id))
      .filter((a) => a && !seen.has(a.id));
    recentItems.forEach((a) => seen.add(a.id));
    if (recentItems.length) {
      sections.push({ title: "Recently Run", items: recentItems });
    }

    const morePrimary = sortDomainActions(
      actions.filter((a) => !seen.has(a.id) && a.prominence !== "palette_only" && !a.danger)
    ).slice(0, 6);
    if (morePrimary.length) {
      sections.push({ title: "More Actions", items: morePrimary });
    }
    return sections.length ? sections : [{ title: "Actions", items: sortDomainActions(actions) }];
  }

  if (group === "all") {
    const sections = [];
    PALETTE_GROUP_ORDER.filter((g) => g !== "smart" && g !== "all").forEach((gid) => {
      const grpItems = sortDomainActions(actions.filter((a) => defaultGroupForAction(a) === gid));
      if (grpItems.length) {
        sections.push({ title: `${PALETTE_GROUP_LABELS[gid]} (${grpItems.length})`, items: grpItems });
      }
    });
    return sections;
  }

  const domainItems = sortDomainActions(actions.filter((a) => defaultGroupForAction(a) === group));
  if (!domainItems.length) return [];
  return [
    {
      title: `${PALETTE_GROUP_LABELS[group] || group}${state.paletteMnemonicMode ? " · press keycap to run" : ""}`,
      items: domainItems,
    },
  ];
}

export function getFilteredPalette() {
  return getPaletteSections().flatMap((sec) => sec.items);
}

export function renderPaletteTabs() {
  const bar = document.getElementById("palette-tabs");
  if (!bar) return;
  const tabs = getAvailablePaletteTabs();
  bar.innerHTML = tabs
    .map(
      (t) => `
      <button type="button" class="palette-tab ${t.id === state.paletteGroup ? "is-active" : ""}" data-group="${esc(t.id)}">
        <span>${esc(t.label)}</span>
        ${t.count !== null ? `<span class="palette-tab-cnt">${t.count}</span>` : ""}
      </button>`
    )
    .join("");
  bar.querySelectorAll(".palette-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      setPaletteGroup(btn.dataset.group);
      document.getElementById("palette-input")?.focus();
    });
  });
}

function smartPrefillForAction(action) {
  const pre = { ...(state.palettePrefill || {}) };
  if (action.id === "media.svg.render") {
    const sel = getSelectedPathsForOp()[0] || activeTab().path;
    if (sel && /\.(svg|svgz)$/i.test(sel)) {
      if (!pre.svg_path) pre.svg_path = sel;
      if (!pre.output) pre.output = sel.replace(/\.(svg|svgz)$/i, ".png");
    }
  }
  return pre;
}

export function renderPaletteInspector(action) {
  const pane = document.getElementById("palette-inspector");
  if (!pane) return;
  if (!action) {
    pane.innerHTML = '<div class="empty-box">No action selected.</div>';
    return;
  }

  const schema = action.input_schema || {};
  const props = schema.properties || {};
  const requiredSet = new Set(schema.required || []);
  const propEntries = Object.entries(props);
  const prefill = smartPrefillForAction(action);

  const safetyCls = action.danger
    ? "danger"
    : action.safety === "write"
      ? "warn"
      : action.safety === "interactive"
        ? "info"
        : "ok";
  const safetyLabel = action.danger ? "⚠ danger" : action.safety || "read";

  const fieldsHtml = propEntries.length
    ? propEntries
        .map(([key, prop]) => {
          const isReq = requiredSet.has(key);
          const pType = prop.type || "string";
          const val = prefill[key] !== undefined ? prefill[key] : prop.default;
          const desc = prop.description || "";
          const reqMark = isReq ? '<span class="req-star" title="Required">*</span>' : "";

          if (pType === "boolean") {
            return `
              <label class="schema-field schema-check">
                <input type="checkbox" data-param="${esc(key)}" data-type="boolean" ${val ? "checked" : ""} />
                <span><strong>${esc(key)}</strong>${desc ? ` <span class="muted">— ${esc(desc)}</span>` : ""}</span>
              </label>`;
          }
          if (Array.isArray(prop.enum) && prop.enum.length) {
            return `
              <div class="schema-field">
                <label class="schema-label">${esc(key)}${reqMark}${desc ? ` <span class="muted">${esc(desc)}</span>` : ""}</label>
                <select class="schema-input" data-param="${esc(key)}" data-type="string" data-required="${isReq ? "1" : "0"}">
                  ${prop.enum
                    .map((opt) => `<option value="${esc(opt)}" ${String(val ?? "") === String(opt) ? "selected" : ""}>${esc(opt)}</option>`)
                    .join("")}
                </select>
              </div>`;
          }
          if (pType === "integer" || pType === "number") {
            return `
              <div class="schema-field">
                <label class="schema-label">${esc(key)}${reqMark}${desc ? ` <span class="muted">${esc(desc)}</span>` : ""}</label>
                <input class="schema-input" type="number" data-param="${esc(key)}" data-type="${esc(pType)}" data-required="${isReq ? "1" : "0"}" value="${val !== undefined && val !== null ? esc(val) : ""}" placeholder="${prop.default !== undefined ? `default: ${esc(prop.default)}` : ""}" />
              </div>`;
          }
          const strVal = Array.isArray(val) ? val.join(", ") : val ?? "";
          const ph =
            pType === "array"
              ? desc || "Comma-separated values..."
              : desc || (isReq ? `Required: ${key}...` : `Optional ${key}...`);
          return `
            <div class="schema-field">
              <label class="schema-label">${esc(key)}${reqMark}${pType === "array" ? ' <span class="muted">(comma-separated)</span>' : ""}</label>
              <input class="schema-input" type="text" data-param="${esc(key)}" data-type="${esc(pType)}" data-required="${isReq ? "1" : "0"}" value="${esc(strVal)}" placeholder="${esc(ph)}" />
            </div>`;
        })
        .join("")
    : '<div class="muted" style="font-size:11.5px;">No parameters required — press <kbd>Enter</kbd> to run immediately.</div>';

  const dangerHtml = action.danger
    ? `
      <label class="palette-danger-box">
        <input id="palette-danger-confirm" type="checkbox" />
        <span><strong>Destructive action</strong> — confirm before running (dry-run is always safe).</span>
      </label>`
    : "";

  pane.innerHTML = `
    <div class="palette-insp-scroll">
      <div class="palette-insp-head">
        <div class="palette-insp-title">${esc(action.title)}</div>
        <div class="pill-row" style="margin-top:4px;">
          <span class="pill ${safetyCls}">${safetyLabel}</span>
          <span class="pill">${esc(action.scope || "repo")}</span>
          <span class="pill accent">${esc(action.id)}</span>
          ${action.mnemonic ? `<span class="pill" title="Domain popup hotkey">key: ${esc(action.mnemonic)}</span>` : ""}
        </div>
        <p class="palette-insp-desc">${esc(action.description || "")}</p>
      </div>

      <div id="palette-form" class="schema-form">
        ${fieldsHtml}
      </div>

      ${dangerHtml}

      <details class="palette-raw-json">
        <summary class="muted">Raw JSON params override</summary>
        <input id="palette-params" type="text" placeholder='Optional JSON override (e.g. {"jobs": 4})' />
      </details>
    </div>

    <div class="palette-insp-actions">
      <button type="button" id="palette-dry-btn" class="pill-btn" title="Plan without mutating disk (Alt+Enter)">Dry Run</button>
      <button type="button" id="palette-run-btn" class="pill-btn ${action.danger ? "danger" : "accent"}" title="Execute action (Enter / Ctrl+Enter)">▶ Run Action</button>
    </div>
  `;

  document.getElementById("palette-run-btn")?.addEventListener("click", () =>
    executePaletteSelection(action, { forceDryRun: false, fromForm: true })
  );
  document.getElementById("palette-dry-btn")?.addEventListener("click", () =>
    executePaletteSelection(action, { forceDryRun: true, fromForm: true })
  );
}

export function renderPaletteList() {
  const list = document.getElementById("palette-list");
  const sections = getPaletteSections();
  const items = sections.flatMap((s) => s.items);
  state.paletteIndex = Math.min(state.paletteIndex, Math.max(0, items.length - 1));
  list.innerHTML = "";

  if (items.length === 0) {
    list.innerHTML = '<div class="empty-box">No actions match for this context.</div>';
    renderPaletteInspector(null);
    return;
  }

  let flatIdx = 0;
  const showMnemonics = state.paletteGroup !== "smart" && state.paletteGroup !== "all" && !(document.getElementById("palette-input")?.value || "").trim();

  sections.forEach((sec) => {
    const hdr = document.createElement("div");
    hdr.className = "palette-group-hdr";
    hdr.textContent = sec.title;
    list.appendChild(hdr);

    sec.items.forEach((a) => {
      const idx = flatIdx++;
      const row = document.createElement("div");
      row.className = `palette-row ${idx === state.paletteIndex ? "is-selected" : ""} ${a.danger ? "is-danger" : ""}`;
      row.dataset.idx = String(idx);
      const mnemonicBadge =
        showMnemonics && a.mnemonic
          ? `<kbd class="mnemonic-key">${esc(a.mnemonic)}</kbd>`
          : "";
      const scopeBadge =
        a.scope === "workspace"
          ? '<span class="mini-badge fn" title="Workspace-global action">ws</span>'
          : a.scope === "file"
            ? '<span class="mini-badge cls" title="File-level action">file</span>'
            : "";
      const reqBadge = a.has_required_params
        ? '<span class="mini-badge cls" title="Requires input parameters">form</span>'
        : "";
      const dangerBadge = a.danger ? '<span class="mini-badge err">⚠</span>' : "";

      row.innerHTML = `
        <div class="palette-row-main">
          ${mnemonicBadge}
          <div class="palette-row-text">
            <div class="palette-row-title">${esc(a.title)}</div>
            <div class="palette-row-desc">${esc(a.id)}</div>
          </div>
        </div>
        <div class="nav-item-badges">
          ${dangerBadge}${reqBadge}${scopeBadge}
          <span class="pill">${esc(defaultGroupForAction(a))}</span>
        </div>
      `;
      row.addEventListener("click", () => {
        if (state.paletteIndex === idx) {
          executePaletteSelection(a, { fromForm: false });
        } else {
          state.paletteIndex = idx;
          renderPaletteList();
        }
      });
      row.addEventListener("dblclick", () => executePaletteSelection(a, { fromForm: false }));
      list.appendChild(row);
    });
  });

  const activeRow = list.querySelector(".palette-row.is-selected");
  activeRow?.scrollIntoView({ block: "nearest" });
  renderPaletteInspector(items[state.paletteIndex]);
}

function collectPaletteParams(action) {
  const params = {};
  const form = document.getElementById("palette-form");
  const schema = action.input_schema || {};
  const props = schema.properties || {};
  const required = schema.required || [];
  let missingEl = null;

  if (form) {
    form.querySelectorAll("[data-param]").forEach((el) => {
      const key = el.dataset.param;
      const pType = el.dataset.type || "string";
      const prop = props[key] || {};
      if (pType === "boolean") {
        if (el.checked !== Boolean(prop.default)) {
          params[key] = el.checked;
        }
      } else if (pType === "integer" || pType === "number") {
        const raw = el.value.trim();
        if (raw !== "") {
          const num = pType === "integer" ? parseInt(raw, 10) : parseFloat(raw);
          if (!Number.isNaN(num)) params[key] = num;
        }
      } else if (pType === "array") {
        const raw = el.value.trim();
        if (raw) {
          params[key] = raw.split(",").map((s) => s.trim()).filter(Boolean);
        }
      } else {
        const raw = el.value.trim();
        if (raw !== "") {
          params[key] = raw;
        }
      }
      if (required.includes(key) && (params[key] === undefined || params[key] === "")) {
        if (!missingEl) missingEl = el;
      }
    });
  }

  const rawJsonEl = document.getElementById("palette-params");
  const rawParams = (rawJsonEl?.value || "").trim();
  if (rawParams) {
    try {
      Object.assign(params, JSON.parse(rawParams));
    } catch {
      showToast("Invalid JSON in params override", { variant: "err" });
      return { error: "invalid_json" };
    }
  }

  // Re-check required after raw JSON merge
  const missingKey = required.find((k) => params[k] === undefined || params[k] === "");
  if (missingKey) {
    return { missingKey, missingEl };
  }
  return { params };
}

export async function executePaletteSelection(action, { forceDryRun = null, fromForm = false } = {}) {
  if (!action) return;
  const dryRun = forceDryRun !== null ? forceDryRun : Boolean(document.getElementById("palette-dry-run")?.checked);
  const collected = collectPaletteParams(action);
  if (collected.error) return;

  if (collected.missingKey) {
    if (collected.missingEl) {
      collected.missingEl.focus();
      collected.missingEl.select?.();
    }
    showToast(`Enter required parameter: ${collected.missingKey}`, { variant: "warn", ttl: 2200 });
    return;
  }

  if (action.danger && !dryRun) {
    const confirmBox = document.getElementById("palette-danger-confirm");
    if (!confirmBox || !confirmBox.checked) {
      confirmBox?.focus();
      showToast("Check the confirmation box before running a destructive action (or use Dry Run)", {
        variant: "err",
        ttl: 3000,
      });
      return;
    }
  }

  recordRecentAction(action.id);
  closeAllModals();
  await runRegisteredAction(action.id, collected.params || {}, dryRun);
  if (!dryRun && action.safety === "write") {
    hooks.loadCurrentView?.({ refresh: true });
  }
}

/** Smart action launcher for Cockpit cards & Smart Bar: runs safe 0-param actions directly, opens form for parameterized/danger actions. */
export async function triggerSmartAction(actionSpecOrId, { prefillParams = null } = {}) {
  const spec =
    typeof actionSpecOrId === "string"
      ? (state.inspectData?.available_actions || state.paletteActions || []).find((a) => a.id === actionSpecOrId)
      : actionSpecOrId;
  const actionId = typeof actionSpecOrId === "string" ? actionSpecOrId : spec?.id;
  if (!actionId) return;

  if (spec && (spec.has_required_params || spec.danger)) {
    await openPalette({ actionId, prefillParams });
    return;
  }
  recordRecentAction(actionId);
  await runRegisteredAction(actionId, prefillParams || {}, false);
  if (spec?.safety === "write") {
    hooks.loadCurrentView?.({ refresh: true });
  }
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
