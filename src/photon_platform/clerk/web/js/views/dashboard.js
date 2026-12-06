/** Adaptive Dashboards: Workspace Fleet, Organization, Repo Cockpit, Home (~) & Root (/). */

import {
  state,
  hooks,
  apiGet,
  apiPost,
  esc,
  fmtBytesZero,
  basename,
  isPhotonApp,
  showToast,
  showConsoleOutput,
} from "../state.js";
import { fileIcon, fileNameClass, saIcon } from "../icons.js";
import {
  activeTab,
  saveTabs,
  addNewTab,
  navigateTo,
  setMode,
  renderChrome,
} from "../tabs.js";
import {
  runRegisteredAction,
  launchRepoSite,
  launchRepoFolio,
  stopRepoFolio,
  openExternal,
} from "../actions.js";
import { openPalette, triggerSmartAction } from "../modals.js";
import {
  renderSrcDashboard,
  renderDocsrcDashboard,
  renderResourcesDashboard,
} from "./explorers.js";

function renderSmartActionBarHtml(data, { showSuggested = true } = {}) {
  const actions = data.available_actions || [];
  if (!actions.length) return "";
  const byId = new Map(actions.map((a) => [a.id, a]));
  const recIds = data.recommended_actions || [];
  const groups = data.action_groups || [];

  let suggestedSection = "";
  if (showSuggested) {
    const suggested = [];
    const seen = new Set();
    for (const id of recIds) {
      const spec = byId.get(id);
      if (spec && !spec.danger && !seen.has(id)) {
        suggested.push(spec);
        seen.add(id);
      }
      if (suggested.length >= 4) break;
    }
    for (const id of state.recentActions || []) {
      if (suggested.length >= 4) break;
      const spec = byId.get(id);
      if (spec && !spec.danger && !seen.has(id)) {
        suggested.push(spec);
        seen.add(id);
      }
    }
    const suggestedHtml = suggested
      .map(
        (a) =>
          `<button type="button" class="tool-btn smart-run-btn ${a.prominence === "primary" ? "accent" : ""}" data-action="${esc(a.id)}" title="${esc(a.description)}">${esc(a.title.replace(/\s*\(publish\)$/i, ""))}${a.has_required_params ? "…" : ""}</button>`
      )
      .join("");
    if (suggestedHtml) {
      suggestedSection = `
      <div class="smart-action-group">
        <span class="smart-bar-label">Suggested</span>
        ${suggestedHtml}
      </div>`;
    }
  }

  const domainBtnsHtml = groups
    .map(
      (g) =>
        `<button type="button" class="domain-pill-btn" data-group="${esc(g.id)}" title="Open ${esc(g.label)} actions (,${esc(g.key || "")})">
          <span>${esc(g.short || g.label)}</span>
          <span class="muted">${g.count}</span>
          ${g.key ? `<kbd>,${esc(g.key)}</kbd>` : ""}
        </button>`
    )
    .join("");

  return `
    <div class="smart-action-bar ${showSuggested ? "" : "is-compact"}">
      ${suggestedSection}
      <div class="smart-action-group">
        <span class="smart-bar-label">Actions</span>
        ${domainBtnsHtml}
        <button type="button" class="domain-pill-btn smart-open-all" title="Open Smart Command Hub (Ctrl+P / :)">
          <span>Hub</span>
          <span class="muted">${actions.length}</span>
          <kbd>Ctrl+P</kbd>
        </button>
      </div>
    </div>
  `;
}

// ---- Shared Situational Awareness (SA) Prompt & Annunciator Renderers ----

function renderGitFlagsHtml(r, { compact = false } = {}) {
  const hasGit = Boolean(r.has_git || r.branch || (r.capabilities || []).includes("git"));
  if (!hasGit) {
    return `<span class="sa-git-flags is-nogit" title="Not a Git repository"><span class="sa-gflag is-off">—</span></span>`;
  }
  const staged = Number(r.staged_count || 0);
  const unstaged = Number(r.unstaged_count || 0);
  const untracked = Number(r.untracked_count || 0);
  const stash = Number(r.stash_count || 0);
  const ahead = Number(r.ahead || 0);
  const behind = Number(r.behind || 0);
  const isClean = !r.is_dirty && staged === 0 && unstaged === 0 && untracked === 0;

  const slot = (sym, val, cls, label) => {
    const active = val > 0;
    const text = active ? `${sym}${val}` : sym;
    return `<span class="sa-gflag ${active ? `is-on ${cls}` : "is-off"}" title="${esc(label)}: ${val}">${esc(text)}</span>`;
  };

  const cleanGlyph = `<span class="sa-gflag ${isClean ? "is-on sa-g-clean" : "is-off"}" title="${isClean ? "Working tree clean" : `Working tree dirty (${r.dirty_count || unstaged + staged + untracked})`}">✓</span>`;

  const items = compact
    ? [
        cleanGlyph,
        slot("+", staged, "sa-g-staged", "Staged"),
        slot("!", unstaged, "sa-g-unstaged", "Unstaged"),
        slot("?", untracked, "sa-g-untracked", "Untracked"),
        slot("↑", ahead, "sa-g-ahead", "Ahead of upstream"),
        slot("↓", behind, "sa-g-behind", "Behind upstream"),
      ]
    : [
        cleanGlyph,
        slot("+", staged, "sa-g-staged", "Staged"),
        slot("!", unstaged, "sa-g-unstaged", "Unstaged"),
        slot("?", untracked, "sa-g-untracked", "Untracked"),
        slot("$", stash, "sa-g-stash", "Stashed"),
        slot("↑", ahead, "sa-g-ahead", "Ahead of upstream"),
        slot("↓", behind, "sa-g-behind", "Behind upstream"),
      ];

  return `<span class="sa-git-flags ${compact ? "is-compact" : ""}">${items.join("")}</span>`;
}

function renderMiniSaRackHtml(r) {
  const caps = r.capabilities || [];
  const hasPkg = caps.includes("python_pkg") || (r.py_file_count || 0) > 0;
  const hasTests = caps.includes("has_tests") || (r.test_file_count || 0) > 0;
  const hasRst = caps.includes("sphinx_docs") || r.has_docsrc;
  const docsSt = r.docs_status || "none";
  const hasSite = caps.includes("has_site") || r.has_docs;
  const hasLogs = caps.includes("has_logs") || Boolean(r.latest_log_date);
  const hasMed = caps.includes("has_medallion") || Boolean(r.medallion_path);
  const hasBnr = caps.includes("has_social_banners");
  const hasCodex = caps.includes("book_codex") || caps.includes("folio_scans") || (r.book_subtrees || []).length > 0;
  const hasStudio = caps.includes("studio_video") || (r.video_package_count || 0) > 0;
  const todos = Number(r.todo_count || 0);

  const siteState =
    docsSt === "fresh"
      ? "is-on tone-ok"
      : docsSt === "stale"
        ? "is-warn tone-warn"
        : docsSt === "missing"
          ? "is-warn tone-danger"
          : hasSite
            ? "is-on tone-ok"
            : "is-off";
  const siteTitle =
    docsSt === "fresh"
      ? "Site: built & fresh"
      : docsSt === "stale"
        ? "Site: stale (rebuild needed)"
        : docsSt === "missing"
          ? "Site: MISSING build (docsrc present)"
          : hasSite
            ? "Site: available"
            : "Site: none";

  const led = (icon, cls, title) =>
    `<span class="sa-led ${cls}" title="${esc(title)}">${saIcon(icon)}</span>`;

  return `<div class="sa-mini-rack" aria-label="Repo SA instruments">
    ${led("pkg", hasPkg ? "is-on tone-blue" : "is-off", hasPkg ? `Python pkg (${r.py_file_count || 0} .py)` : "Missing: Python package")}
    ${led("tests", hasTests ? "is-on tone-ok" : "is-off", hasTests ? `Tests (${r.test_file_count || 0} files)` : "Missing: tests/")}
    ${led("rst", hasRst ? "is-on tone-accent" : "is-off", hasRst ? `Sphinx docsrc (${r.docsrc_rst_count || 0} RST)` : "Missing: docsrc/")}
    ${led("site", siteState, siteTitle)}
    ${led("log", hasLogs ? "is-on tone-cyan" : "is-off", hasLogs ? `Logs (${r.latest_log_date || "present"})` : "Missing: docsrc/log/")}
    ${led("med", hasMed ? "is-on tone-accent" : "is-off", hasMed ? "Medallion present" : "Missing: medallion.svg")}
    ${led("bnr", hasBnr ? "is-on tone-pink" : "is-off", hasBnr ? "Social banners present" : "Missing: social banner")}
    ${led("book", hasCodex ? "is-on tone-accent" : "is-off", hasCodex ? `Codex (${r.folio_png_count || 0} scans · ${r.folio_rst_count || 0} folios)` : "Not a Book Codex")}
    ${led("vid", hasStudio ? "is-on tone-warn" : "is-off", hasStudio ? `Studio (${r.video_package_count || 0} pkgs · ${r.youtube_published_count || 0} YT)` : "No studio videos")}
    ${led("todo", todos > 0 ? "is-warn tone-warn" : "is-off", todos > 0 ? `${todos} open todo(s)` : "0 open todos")}
  </div>`;
}

function bindSmartActionBar(container, data) {
  const byId = new Map((data.available_actions || []).map((a) => [a.id, a]));
  container.querySelectorAll(".smart-run-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.action;
      triggerSmartAction(byId.get(id) || id);
    });
  });
  container.querySelectorAll(".domain-pill-btn[data-group]").forEach((btn) => {
    btn.addEventListener("click", () => openPalette({ group: btn.dataset.group, mnemonicMode: true }));
  });
  container.querySelector(".smart-open-all")?.addEventListener("click", () => openPalette({ group: "smart" }));
}

// ---- 1. Adaptive Dashboard View ----
export async function loadDashboardView({ refresh = false } = {}) {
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
  } else if (level === "subtree" && data.context?.subtree === "resources" && data.repo) {
    const tree = await apiGet(`/api/tree/resources?path=${encodeURIComponent(tab.path)}`);
    renderResourcesDashboard(container, data, tree);
  } else if (data.repo) {
    renderRepoDashboard(container, data);
  } else {
    const sysData = await apiGet(
      `/api/system/dashboard?path=${encodeURIComponent(tab.path)}&refresh=${refresh}`
    );
    renderSystemDashboard(container, sysData, { refresh });
  }
}

let sizeScanSeq = 0;

export function renderMeterBar(pct, severity = "ok") {
  const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
  return `<div class="meter-track"><div class="meter-fill ${esc(severity)}" style="width:${clamped}%"></div></div>`;
}

export function renderSystemDashboard(container, sys, { refresh = false } = {}) {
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
  document.getElementById("sys-refresh-btn")?.addEventListener("click", () => hooks.loadCurrentView?.({ refresh: true }));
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
      hooks.loadCurrentView?.();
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

export function renderStorageBreakdown(panel, sdata) {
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

export function renderWorkspaceDashboard(container, data) {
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
    .map((r) => {
      const branchCls = !r.branch ? "is-off" : r.branch === "main" || r.branch === "master" ? "sa-branch-main" : "sa-branch-feat";
      return `
      <tr class="repo-row" data-path="${esc(r.path)}">
        <td>
          <div class="repo-cell-name">
            ${r.medallion_path ? `<img class="mini-medallion" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="" />` : ""}
            <span>${esc(r.org)}/${esc(r.name)}</span>
          </div>
        </td>
        <td><span class="sa-arch-tag">${esc(r.archetype)}</span></td>
        <td>
          <div class="sa-git-cell">
            <span class="sa-branch ${branchCls}">${esc(r.branch || "—")}</span>
            <span class="sa-dot">•</span>
            ${renderGitFlagsHtml(r, { compact: true })}
          </div>
        </td>
        <td>${renderMiniSaRackHtml(r)}</td>
        <td class="muted sa-commit-cell" title="${esc(r.last_commit_subject || "")}">${esc(r.last_commit_subject || "")}</td>
      </tr>`;
    })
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
      <table class="repo-table sa-org-table">
        <thead>
          <tr>
            <th>Repository</th>
            <th>Type</th>
            <th>Git SA</th>
            <th title="Fixed-slot SA instruments: pkg · tests · rst · site · log · med · banner · codex · studio · todos">Instruments (SA)</th>
            <th>Latest Commit</th>
          </tr>
        </thead>
        <tbody>${attentionRowsHtml}</tbody>
      </table>`
        : ""
    }
    ${renderSmartActionBarHtml(data)}
  `;

  bindSmartActionBar(container, data);
  document.getElementById("ws-refresh-btn")?.addEventListener("click", () => hooks.loadCurrentView?.({ refresh: true }));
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
      hooks.loadCurrentView?.();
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

export function filterOrgRepos(repos, tab) {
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

export function renderOrgDashboard(container, data) {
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
        .map((r) => {
          const branchCls = !r.branch ? "is-off" : r.branch === "main" || r.branch === "master" ? "sa-branch-main" : "sa-branch-feat";
          return `
          <div class="repo-card" data-path="${esc(r.path)}">
            <div class="card-top">
              <div class="repo-cell-name">
                ${r.medallion_path ? `<img class="mini-medallion" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="" />` : ""}
                <span>${esc(r.name)}</span>
                ${r.version ? `<span class="muted">v${esc(r.version)}</span>` : ""}
              </div>
              <span class="pill">${esc(r.archetype)}</span>
            </div>
            <div class="muted sa-ellipsis">${esc(r.description || r.last_commit_subject || "")}</div>
            <div class="sa-org-card-foot">
              <span class="sa-branch ${branchCls}">${saIcon("branch")}${esc(r.branch || "no-git")}</span>
              ${renderGitFlagsHtml(r, { compact: true })}
            </div>
            ${renderMiniSaRackHtml(r)}
          </div>`;
        })
        .join("")}</div>`
    : `<table class="repo-table sa-org-table">
        <thead>
          <tr>
            <th>Repository</th>
            <th>Type</th>
            <th>Git SA</th>
            <th title="Fixed-slot SA instruments: pkg · tests · rst · site · log · med · banner · codex · studio · todos">Instruments (SA)</th>
            <th>Latest Commit</th>
          </tr>
        </thead>
        <tbody>
          ${filtered
            .map((r, idx) => {
              const branchCls = !r.branch ? "is-off" : r.branch === "main" || r.branch === "master" ? "sa-branch-main" : "sa-branch-feat";
              return `
            <tr class="repo-row ${idx === tab.selectedIndex ? "is-selected" : ""}" data-path="${esc(r.path)}" data-idx="${idx}">
              <td>
                <div class="repo-cell-name">
                  ${r.medallion_path ? `<img class="mini-medallion" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="" />` : ""}
                  <span>${esc(r.name)}</span>
                  ${r.version ? `<span class="muted">v${esc(r.version)}</span>` : ""}
                  ${r.press_series ? `<span class="sa-press-tag">${esc(r.press_series)}</span>` : ""}
                </div>
              </td>
              <td><span class="sa-arch-tag">${esc(r.archetype)}</span></td>
              <td>
                <div class="sa-git-cell">
                  <span class="sa-branch ${branchCls}">${esc(r.branch || "—")}</span>
                  <span class="sa-dot">•</span>
                  ${renderGitFlagsHtml(r, { compact: true })}
                </div>
              </td>
              <td>${renderMiniSaRackHtml(r)}</td>
              <td class="muted sa-commit-cell" title="${esc(r.last_commit_subject || "")}">${esc(r.last_commit_subject || "")}</td>
            </tr>`;
            })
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
        <button id="org-new-project" class="pill-btn accent" title="Scaffold a new repository in this org (clerk.init)">+ New Repo</button>
        <button id="org-toggle-cards" class="pill-btn">${tab.orgCardView ? "Table View" : "Card View"}</button>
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
    ${renderSmartActionBarHtml(data, { showSuggested: false })}
  `;

  bindSmartActionBar(container, data);
  document.getElementById("org-new-project")?.addEventListener("click", () =>
    openPalette({ actionId: "clerk.init", prefillParams: { org: org.org } })
  );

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

export function renderRepoDashboard(container, data) {
  const r = data.repo;
  const actions = data.available_actions || [];
  const subtrees = data.subtrees || [];
  const subtreeByName = new Map(subtrees.map((s) => [s.name, s]));
  const siteInfo = data.site || {};
  const hasSite = Boolean(siteInfo.available && siteInfo.url);
  const caps = r.capabilities || [];
  const hasFolio = caps.includes("folio_scans") || caps.includes("folio_review");
  const hasSphinx = caps.includes("sphinx_docs") || r.has_docsrc;
  const hasGit = Boolean(r.has_git || caps.includes("git") || r.branch);
  const hasTests = caps.includes("has_tests") || (r.test_file_count || 0) > 0;
  const hasPython = caps.includes("python_pkg") || (r.py_file_count || 0) > 0;
  const hasLogs = caps.includes("has_logs") || Boolean(r.latest_log_date);
  const hasMed = caps.includes("has_medallion") || Boolean(r.medallion_path);
  const hasBnr = caps.includes("has_social_banners");
  const hasSvgs = caps.includes("has_svgs") || (r.svg_count || 0) > 0;
  const hasImgs = caps.includes("has_images");
  const hasBook = caps.includes("book_codex") || (r.book_subtrees || []).length > 0;
  const hasScans = caps.includes("folio_scans") || (r.folio_png_count || 0) > 0;
  const hasApp = Boolean(r.has_apparatus || caps.includes("scholarly_apparatus"));
  const hasPdf = (r.pdf_count || 0) > 0;
  const hasStudio = caps.includes("studio_video") || caps.includes("has_videos") || (r.video_package_count || 0) > 0;
  const hasYt = (r.youtube_published_count || 0) > 0;
  const hasAudio = caps.includes("has_audio");
  const hasCad = caps.includes("has_cad");
  const hasMcp = caps.includes("mcp_server");
  const hasAgents = caps.includes("agent_host");
  const hasUv = caps.includes("uv_member");
  const todos = Number(r.todo_count || 0);
  const actionById = new Map(actions.map((a) => [a.id, a]));
  const folioSess = data.folio_session || null;

  const shortLogDate = r.latest_log_date ? String(r.latest_log_date).split("-")[0] : "";
  const verifiedFolios = r.folio_review_stats?.verified || 0;
  const reviewStr = Object.entries(r.folio_review_stats || {})
    .map(([k, v]) => `${k}: ${v}`)
    .join(" · ");

  // Helper to render a single fixed-position SA annunciator lamp
  const lamp = ({ id, icon, label, val = "", stateCls = "is-off", tone = "", title = "", extraHtml = "" }) => {
    const st = stateCls === "is-off" ? "off" : stateCls === "is-warn" ? "warn" : "on";
    return `<button type="button" class="sa-lamp ${stateCls} ${tone}" data-lamp="${esc(id)}" data-state="${st}" title="${esc(title)}">
      ${saIcon(icon)}
      <span class="sa-lamp-key">${esc(label)}</span>
      ${val !== "" && val !== 0 && val !== null && val !== undefined ? `<span class="sa-lamp-val">${esc(String(val))}</span>` : ""}
      ${extraHtml}
    </button>`;
  };

  // Site lamp 4-state semantics (fresh green / stale amber / missing-build red / none dim)
  const docsStatus = r.docs_status || "none";
  const siteStateCls =
    docsStatus === "fresh"
      ? "is-on"
      : docsStatus === "stale" || docsStatus === "missing"
        ? "is-warn"
        : hasSite
          ? "is-on"
          : "is-off";
  const siteTone =
    docsStatus === "fresh"
      ? "tone-ok"
      : docsStatus === "stale"
        ? "tone-warn"
        : docsStatus === "missing"
          ? "tone-danger"
          : hasSite
            ? "tone-ok"
            : "";
  const siteVal =
    docsStatus === "stale"
      ? "stale"
      : docsStatus === "missing"
        ? "!"
        : hasSite
          ? "↗"
          : "";
  const siteTitle =
    docsStatus === "fresh"
      ? "Website fresh — click to open (Shift+Click for browser)"
      : docsStatus === "stale"
        ? "Website stale (docsrc newer than build) — click to open, or ,d to rebuild"
        : docsStatus === "missing"
          ? "Missing docs/ build (docsrc present) — click to build Sphinx docs"
          : hasSite
            ? "Built website ready — click to open (Shift+Click for browser)"
            : "Missing: no built website or docsrc — click for Docs actions (,d)";

  // Folio lamp (live cyan + stop button / ready blue / dim off)
  const folActive = hasFolio || (r.folio_rst_count || 0) > 0;
  const folStateCls = folActive ? "is-on" : "is-off";
  const folTone = folioSess ? "tone-live" : folActive ? "tone-blue" : "";
  const folVal = folioSess
    ? `:${folioSess.port}`
    : r.folio_rst_count > 0
      ? `${r.folio_rst_count} ↗`
      : hasFolio
        ? "↗"
        : "";
  const folStopHtml = folioSess
    ? `<span class="sa-lamp-stop" id="sa-folio-stop" title="Stop Folio Review server on :${esc(folioSess.port)}">×</span>`
    : "";
  const folTitle = folioSess
    ? `Folio Review LIVE on :${folioSess.port} — click to open (Shift+Click browser, × to stop)`
    : folActive
      ? `Folio Viewer (${r.folio_rst_count || 0} RST folios) — click to launch (Shift+Click browser)`
      : "No folio scans or folio transcriptions";

  const row1Html = `
    <div class="sa-ann-row">
      <div class="sa-group">
        <span class="sa-grp-lbl">CODE</span>
        ${lamp({
          id: "pkg",
          icon: "pkg",
          label: "pkg",
          val: hasPython ? r.py_file_count || "" : "",
          stateCls: hasPython ? "is-on" : "is-off",
          tone: hasPython ? "tone-blue" : "",
          title: hasPython ? `Python package (${r.py_file_count} .py files) — click to explore src/` : "Missing: Python package (pyproject.toml + src/)",
        })}
        ${lamp({
          id: "tests",
          icon: "tests",
          label: "tst",
          val: hasTests ? r.test_file_count || "" : "",
          stateCls: hasTests ? "is-on" : "is-off",
          tone: hasTests ? "tone-ok" : "",
          title: hasTests ? `Test suite (${r.test_file_count} test files) — click to run pytest` : "Missing: tests/ directory — click for Code actions (,c)",
        })}
      </div>
      <span class="sa-dot">•</span>
      <div class="sa-group">
        <span class="sa-grp-lbl">DOCS</span>
        ${lamp({
          id: "rst",
          icon: "rst",
          label: "rst",
          val: hasSphinx ? r.docsrc_rst_count || "" : "",
          stateCls: hasSphinx ? "is-on" : "is-off",
          tone: hasSphinx ? "tone-accent" : "",
          title: hasSphinx ? `Sphinx docsrc (${r.docsrc_rst_count} RST files) — click to explore docsrc/` : "Missing: Sphinx docsrc/conf.py",
        })}
        ${lamp({
          id: "site",
          icon: "site",
          label: "site",
          val: siteVal,
          stateCls: siteStateCls,
          tone: siteTone,
          title: siteTitle,
        })}
        ${lamp({
          id: "log",
          icon: "log",
          label: "log",
          val: shortLogDate,
          stateCls: hasLogs ? "is-on" : "is-off",
          tone: hasLogs ? "tone-cyan" : "",
          title: hasLogs ? `Journal logs (latest: ${r.latest_log_date || "present"}) — click to explore, Shift+Click to add entry` : "Missing: docsrc/log/ — click to create first journal log entry",
        })}
        ${lamp({
          id: "todo",
          icon: "todo",
          label: "todo",
          val: todos > 0 ? todos : "",
          stateCls: todos > 0 ? "is-warn" : "is-off",
          tone: todos > 0 ? "tone-warn" : "",
          title: todos > 0 ? `${todos} open todo item(s) — click to open Todos workbench (wt)` : "0 open todos — click to open Todos workbench (wt)",
        })}
      </div>
      <span class="sa-dot">•</span>
      <div class="sa-group">
        <span class="sa-grp-lbl">VISUAL</span>
        ${lamp({
          id: "med",
          icon: "med",
          label: "med",
          stateCls: hasMed ? "is-on" : "is-off",
          tone: hasMed ? "tone-accent" : "",
          title: hasMed ? "Medallion SVG present — click to view in Gallery" : "Missing: docsrc/_static/medallion.svg",
        })}
        ${lamp({
          id: "bnr",
          icon: "bnr",
          label: "bnr",
          stateCls: hasBnr ? "is-on" : "is-off",
          tone: hasBnr ? "tone-pink" : "",
          title: hasBnr ? "Social banners present — click to view in Gallery" : "Missing: docsrc/_static/social/banner.png — click to generate banners",
        })}
        ${lamp({
          id: "svg",
          icon: "svg",
          label: "svg",
          val: hasSvgs ? r.svg_count || "" : "",
          stateCls: hasSvgs ? "is-on" : "is-off",
          tone: hasSvgs ? "tone-accent" : "",
          title: hasSvgs ? `${r.svg_count || "SVG"} vector graphics — click to open Gallery` : "No SVG graphics detected",
        })}
        ${lamp({
          id: "img",
          icon: "img",
          label: "img",
          stateCls: hasImgs ? "is-on" : "is-off",
          tone: hasImgs ? "tone-pink" : "",
          title: hasImgs ? "Raster images present — click to open Gallery" : "No raster images detected",
        })}
      </div>
    </div>`;

  const row2Html = `
    <div class="sa-ann-row">
      <div class="sa-group">
        <span class="sa-grp-lbl">CODEX</span>
        ${lamp({
          id: "book",
          icon: "book",
          label: "book",
          val: hasBook ? (r.book_subtrees || []).length || "" : "",
          stateCls: hasBook ? "is-on" : "is-off",
          tone: hasBook ? "tone-accent" : "",
          title: hasBook ? `Book Codex (${(r.book_subtrees || []).length} book subtree(s)) — click to explore docsrc/` : "Not configured as a :layout: book codex",
        })}
        ${lamp({
          id: "scan",
          icon: "scan",
          label: "scan",
          val: hasScans ? r.folio_png_count || "" : "",
          stateCls: hasScans ? "is-on" : "is-off",
          tone: hasScans ? "tone-blue" : "",
          title: hasScans ? `Archival folio scans (${r.folio_png_count} PNG) — click to explore resources/` : "No archival folio scans",
        })}
        ${lamp({
          id: "fol",
          icon: "folio",
          label: "fol",
          val: folVal,
          stateCls: folStateCls,
          tone: folTone,
          title: folTitle,
          extraHtml: folStopHtml,
        })}
        ${lamp({
          id: "app",
          icon: "app",
          label: "app",
          val: hasApp ? verifiedFolios || "" : "",
          stateCls: hasApp ? "is-on" : "is-off",
          tone: hasApp ? "tone-ok" : "",
          title: hasApp ? `Scholarly apparatus present${reviewStr ? ` (${reviewStr})` : ""} — click to explore resources/` : "Missing: scholarly apparatus (persons/citations/glossary)",
        })}
        ${lamp({
          id: "pdf",
          icon: "pdf",
          label: "pdf",
          val: hasPdf ? r.pdf_count : "",
          stateCls: hasPdf ? "is-on" : "is-off",
          tone: hasPdf ? "tone-danger" : "",
          title: hasPdf ? `${r.pdf_count} archival PDF(s) — click to explore resources/` : "No archival PDFs",
        })}
      </div>
      <span class="sa-dot">•</span>
      <div class="sa-group">
        <span class="sa-grp-lbl">MEDIA</span>
        ${lamp({
          id: "vid",
          icon: "vid",
          label: "vid",
          val: hasStudio ? r.video_package_count || "" : "",
          stateCls: hasStudio ? "is-on" : "is-off",
          tone: hasStudio ? "tone-warn" : "",
          title: hasStudio ? `Studio video pipeline (${r.video_package_count} packages) — click for Media actions (,m)` : "No Studio video pipeline",
        })}
        ${lamp({
          id: "yt",
          icon: "yt",
          label: "yt",
          val: hasYt ? r.youtube_published_count : "",
          stateCls: hasYt ? "is-on" : "is-off",
          tone: hasYt ? "tone-danger" : "",
          title: hasYt ? `${r.youtube_published_count} YouTube video(s) published` : "0 YouTube videos published",
        })}
        ${lamp({
          id: "aud",
          icon: "aud",
          label: "aud",
          stateCls: hasAudio ? "is-on" : "is-off",
          tone: hasAudio ? "tone-cyan" : "",
          title: hasAudio ? "Audio / music assets present" : "No audio/music tracks",
        })}
        ${lamp({
          id: "cad",
          icon: "cad",
          label: "cad",
          stateCls: hasCad ? "is-on" : "is-off",
          tone: hasCad ? "tone-blue" : "",
          title: hasCad ? "3D CAD / ingetrazo models present" : "No 3D CAD assets",
        })}
      </div>
      <span class="sa-dot">•</span>
      <div class="sa-group">
        <span class="sa-grp-lbl">OPS</span>
        ${lamp({
          id: "mcp",
          icon: "mcp",
          label: "mcp",
          stateCls: hasMcp ? "is-on" : "is-off",
          tone: hasMcp ? "tone-purple" : "",
          title: hasMcp ? "Exposes an MCP server entry point" : "No MCP server entry point",
        })}
        ${lamp({
          id: "ag",
          icon: "ag",
          label: "ag",
          stateCls: hasAgents ? "is-on" : "is-off",
          tone: hasAgents ? "tone-accent" : "",
          title: hasAgents ? "Canonical agent skills/personas host" : "Not a canonical agent host repo",
        })}
        ${lamp({
          id: "uv",
          icon: "uv",
          label: "uv",
          stateCls: hasUv ? "is-on" : "is-off",
          tone: hasUv ? "tone-cyan" : "",
          title: hasUv ? "Shared uv workspace member" : "Standalone (not an org uv workspace member)",
        })}
      </div>
    </div>`;

  // Compact single-row Subtrees strip (zero duplicate Site/Folio/Explore tags)
  const subtreesHtml = subtrees.length
    ? `
    <div class="sa-strip sa-dirs-strip">
      <span class="sa-row-lbl">DIRS</span>
      <div class="sa-dirs-list">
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
            const isExplorer = st.mode === "dashboard";
            const compactDetail = (st.detail || "")
              .replace(/\s*test\s*files?$/i, "")
              .replace(/\s*files?$/i, "")
              .replace(/\s*items?$/i, "")
              .replace(/index\.html\s*ready/i, "ready");
            return `
            <button type="button" class="sa-dir-chip ${isExplorer ? "is-explorer" : ""}" data-path="${esc(st.path)}" data-mode="${esc(st.mode)}" title="${esc(st.name)}/ — ${esc(st.detail || st.label)} (${isExplorer ? "Split Explorer" : "Files"})">
              ${fileIcon(fakeEntry)}
              <span class="sa-dir-name">${esc(st.name)}/</span>
              ${compactDetail ? `<span class="sa-dir-meta">${esc(compactDetail)}</span>` : ""}
            </button>`;
          })
          .join("")}
      </div>
    </div>`
    : "";

  // Git SA Prompt Strip (inspired by ~/.photon/.prompt & tools/git/_main.sh)
  const branchCls = !hasGit
    ? "is-off"
    : r.branch === "main" || r.branch === "master"
      ? "sa-branch-main"
      : "sa-branch-feat";
  const tagHtml = r.latest_tag
    ? `<span class="sa-tag is-on" title="Latest git tag">${saIcon("tag")}${esc(r.latest_tag)}</span>`
    : `<span class="sa-tag is-off" title="No git tags">${saIcon("tag")}untagged</span>`;

  const gitStripHtml = `
    <div class="sa-strip sa-git-strip" id="sa-git-strip">
      <span class="sa-row-lbl">GIT</span>
      <button type="button" class="sa-git-launch" id="sa-git-workbench" title="Open interactive split-pane Git Workbench (wg)">
        <span class="sa-branch ${branchCls}">${saIcon("branch")}${esc(hasGit ? r.branch || "HEAD" : "no-git")}</span>
        <span class="sa-dot">•</span>
        ${tagHtml}
        <span class="sa-dot">•</span>
        ${renderGitFlagsHtml(r, { compact: false })}
        ${
          r.last_commit_subject
            ? `<span class="sa-dot">•</span><span class="sa-commit-msg" title="${esc(r.last_commit_subject)}">${esc(r.last_commit_subject)}</span>`
            : ""
        }
      </button>
      ${hasGit ? `<button type="button" class="tool-btn sa-strip-btn" id="sa-git-menu" title="Git & Release Actions (,g)">Git ▾</button>` : ""}
    </div>`;

  // Unique detail rows (Books + Agent Routing — only what is NOT already shown above)
  const books = r.book_subtrees || [];
  const booksRowHtml = books.length
    ? `
    <div class="sa-strip sa-meta-strip">
      <span class="sa-row-lbl">BOOKS</span>
      <div class="sa-books-list">
        ${books
          .map((b) => {
            const slug = b.slug && b.slug !== "." ? b.slug : "";
            const targetPath = slug ? `${r.path}/docsrc/${slug}` : `${r.path}/docsrc`;
            return `<button type="button" class="sa-book-chip" data-path="${esc(targetPath)}" title="Explore ${esc(b.title)}${b.year ? ` (${esc(b.year)})` : ""}">${esc(b.title)}</button>`;
          })
          .join("")}
      </div>
      ${reviewStr ? `<span class="sa-review-meta muted" title="Folio review status">${esc(reviewStr)}</span>` : ""}
    </div>`
    : "";

  const skills = r.governing_skills || [];
  const mcps = r.companion_mcp_servers || [];
  const routingRowHtml =
    skills.length || mcps.length
      ? `
    <div class="sa-strip sa-meta-strip sa-routing-strip">
      <span class="sa-row-lbl">AGENT</span>
      <div class="sa-routing-text">
        ${skills.length ? `<span class="muted">skills</span> <span class="sa-routing-val">${esc(skills.join(" · "))}</span>` : ""}
        ${skills.length && mcps.length ? `<span class="sa-dot">•</span>` : ""}
        ${mcps.length ? `<span class="muted">mcp</span> <span class="sa-routing-val">${esc(mcps.join(" · "))}</span>` : ""}
      </div>
    </div>`
      : "";

  container.innerHTML = `
    <div class="sa-cockpit">
      <div class="sa-repo-header">
        <div class="sa-repo-id">
          ${r.medallion_path ? `<img class="sa-medallion" src="/api/raw?path=${encodeURIComponent(r.medallion_path)}" alt="medallion" />` : ""}
          <div class="sa-repo-titles">
            <div class="sa-repo-title-row">
              <h1 class="dash-title">${esc(r.org)} <span class="muted">/</span> ${esc(r.name)}</h1>
              ${r.version ? `<span class="pill accent">v${esc(r.version)}</span>` : ""}
              <span class="sa-arch-tag">${esc(r.archetype)}</span>
              ${r.press_series ? `<span class="sa-dot">•</span><span class="sa-press-tag">${esc(r.press_series)}${r.press_stage ? ` · ${esc(r.press_stage)}` : ""}</span>` : ""}
            </div>
            <p class="sa-repo-desc" title="${esc(r.description || r.path)}">${esc(r.description || r.path)}</p>
          </div>
        </div>
        <div class="toolbar-group sa-ext-tools">
          <button class="tool-btn" id="repo-svxiv-btn" title="Open in svxiv image/SVG viewer (O)">${saIcon("svg")} svxiv</button>
          <button class="tool-btn" id="repo-term-btn" title="Open terminal in repo root (S)">${saIcon("term")} Term</button>
        </div>
      </div>

      ${gitStripHtml}

      <div class="sa-panel" role="region" aria-label="Repository Situational Awareness Annunciator">
        ${row1Html}
        ${row2Html}
      </div>

      ${subtreesHtml}
      ${booksRowHtml}
      ${routingRowHtml}

      ${renderSmartActionBarHtml(data, { showSuggested: false })}
    </div>
  `;

  bindSmartActionBar(container, data);

  // Header external launchers
  document.getElementById("repo-svxiv-btn")?.addEventListener("click", () => openExternal(r.path, "svxiv"));
  document.getElementById("repo-term-btn")?.addEventListener("click", () => openExternal(r.path, "terminal"));

  // Git SA strip clicks
  document.getElementById("sa-git-workbench")?.addEventListener("click", () => setMode("git"));
  document.getElementById("sa-git-menu")?.addEventListener("click", () =>
    openPalette({ group: "git", mnemonicMode: true })
  );

  // Folio inline stop button inside the 'fol' lamp
  document.getElementById("sa-folio-stop")?.addEventListener("click", (e) => {
    e.stopPropagation();
    stopRepoFolio({ path: r.path });
  });

  // Fixed-slot SA annunciator lamp handlers (lit = open/launch, dim = fix/domain)
  const navSubtree = (name, fallbackGroup) => {
    const st = subtreeByName.get(name);
    if (st) {
      navigateTo(st.path, { mode: st.mode || "dashboard" });
    } else if (fallbackGroup) {
      openPalette({ group: fallbackGroup, mnemonicMode: true });
    }
  };

  container.querySelectorAll(".sa-lamp").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      if (e.target.closest(".sa-lamp-stop")) return;
      const id = btn.dataset.lamp;
      const target = e.shiftKey ? (isPhotonApp() ? "browser" : "app") : null;
      switch (id) {
        case "pkg":
          navSubtree("src", "code");
          break;
        case "tests":
          if (hasTests) {
            triggerSmartAction(actionById.get("dev.pytest") || "dev.pytest");
          } else {
            openPalette({ group: "code", mnemonicMode: true });
          }
          break;
        case "rst":
        case "book":
          navSubtree("docsrc", "docs");
          break;
        case "site":
          if (hasSite) {
            launchRepoSite(r.path, { target, relUrl: siteInfo.url });
          } else if (docsStatus === "missing" || hasSphinx) {
            triggerSmartAction(actionById.get("publish.build") || "publish.build");
          } else {
            openPalette({ group: "docs", mnemonicMode: true });
          }
          break;
        case "log":
          if (!hasLogs || e.shiftKey) {
            openPalette({ actionId: "clerk.log" });
          } else {
            navSubtree("docsrc", "docs");
          }
          break;
        case "todo":
          setMode("todos");
          break;
        case "med":
        case "svg":
        case "img":
          if (btn.dataset.state === "on") {
            setMode("gallery");
          } else {
            openPalette({ group: "docs", mnemonicMode: true });
          }
          break;
        case "bnr":
          if (hasBnr) {
            setMode("gallery");
          } else if (actionById.has("publish.social_banner")) {
            triggerSmartAction(actionById.get("publish.social_banner"));
          } else {
            openPalette({ group: "docs", mnemonicMode: true });
          }
          break;
        case "scan":
        case "app":
        case "pdf":
          navSubtree("resources", "docs");
          break;
        case "fol":
          if (folActive) {
            launchRepoFolio(r.path, { target });
          } else {
            openPalette({ group: "docs", mnemonicMode: true });
          }
          break;
        case "vid":
          if (subtreeByName.has("videos")) {
            navSubtree("videos", "media");
          } else if (subtreeByName.has("episodes")) {
            navSubtree("episodes", "media");
          } else {
            openPalette({ group: "media", mnemonicMode: true });
          }
          break;
        case "yt":
          openPalette({ group: "media", mnemonicMode: true });
          break;
        case "aud":
          if (hasAudio) setMode("gallery");
          else openPalette({ group: "media", mnemonicMode: true });
          break;
        case "cad":
          if (hasCad) setMode("files");
          else openPalette({ group: "system", mnemonicMode: true });
          break;
        case "mcp":
        case "ag":
        case "uv":
          openPalette({ group: "system", mnemonicMode: true });
          break;
        default:
          openPalette({ group: "smart" });
      }
    });
  });

  // Subtree chips
  container.querySelectorAll(".sa-dir-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      navigateTo(btn.dataset.path, { mode: btn.dataset.mode || "dashboard" });
    });
    btn.addEventListener("auxclick", (e) => {
      if (e.button === 1) {
        e.preventDefault();
        addNewTab(btn.dataset.path, btn.dataset.mode || "dashboard");
      }
    });
  });

  // Book chips
  container.querySelectorAll(".sa-book-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      navigateTo(btn.dataset.path, { mode: "dashboard" });
    });
    btn.addEventListener("auxclick", (e) => {
      if (e.button === 1) {
        e.preventDefault();
        addNewTab(btn.dataset.path, "dashboard");
      }
    });
  });
}
