/** Dedicated split-pane src/, docsrc/, and resources/ repository subtree explorers. */

import {
  hooks,
  apiGet,
  esc,
  basename,
  parentPath,
  isPhotonApp,
  showToast,
} from "../state.js";
import { fileIcon } from "../icons.js";
import { addNewTab, navigateTo, setMode } from "../tabs.js";
import {
  runRegisteredAction,
  launchRepoSite,
  launchRepoFolio,
  openExternal,
} from "../actions.js";
import { renderMillerPreview } from "./miller.js";

// ---- Dedicated src/ Source Architecture Explorer ----
let splitPreviewSeq = 0;

export async function loadSplitPreview(pane, path, { jumpLine = null, bannerHtml = "", onAfterRender = null } = {}) {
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

export function renderSrcDashboard(container, data, tree) {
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
export function renderDocsrcDashboard(container, data, tree) {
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
    hooks.loadCurrentView?.({ refresh: true });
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
