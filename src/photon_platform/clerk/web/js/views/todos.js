/** Split-Pane Ordered Todos Workbench (live preview, create, archive). */

import { state, apiGet, apiPost, esc, showToast } from "../state.js";
import { activeTab, renderChrome } from "../tabs.js";
import { openExternal } from "../actions.js";
import { loadSplitPreview } from "./explorers.js";

// ---- 5. Todos View ----
export async function loadTodosView() {
  const tab = activeTab();
  const [inspect, todos] = await Promise.all([
    apiGet(`/api/inspect?path=${encodeURIComponent(tab.path)}`),
    apiGet(`/api/todos?path=${encodeURIComponent(tab.path)}`),
  ]);
  state.todosData = todos;
  renderChrome(inspect.context);
  renderTodosList();
}

export function renderTodosList() {
  const tab = activeTab();
  const view = document.getElementById("todos-view");
  const allItems = state.todosData?.items || [];
  const projects = Array.from(new Set(allItems.map((t) => t.project || "Root"))).sort();
  let activeProject = tab.todoProject || "all";
  let localFilter = tab.filter || "";
  let selectedPath = null;

  view.innerHTML = `
    <div class="explorer-shell">
      <div class="explorer-top">
        <div class="dash-header" style="margin-bottom:8px;">
          <div>
            <h1 class="dash-title" style="font-size:16px;">Ordered Todos (${allItems.length})</h1>
            <p class="dash-subtitle">Scope: ${esc(state.todosData?.root || tab.path)}</p>
          </div>
          <div class="toolbar-group">
            <button id="todo-toggle-create" class="pill-btn accent">+ New Todo</button>
            <button id="todo-refresh-btn" class="pill-btn">Refresh</button>
          </div>
        </div>
        <div id="todo-create-bar" class="todo-create-bar" hidden>
          <input id="todo-new-order" class="tool-select" type="number" min="0" max="9999" value="10" style="width:74px;" title="Priority order (lower = higher priority)" />
          <input id="todo-new-title" class="explorer-search" type="text" placeholder="Todo title (creates docsrc/todos/<slug>.rst)..." />
          <select id="todo-new-ext" class="tool-select">
            <option value="rst" selected>.rst</option>
            <option value="md">.md</option>
          </select>
          <button id="todo-create-submit" class="pill-btn ok">Create</button>
          <button id="todo-create-cancel" class="pill-btn">Cancel</button>
        </div>
      </div>

      <div class="split-explorer">
        <div class="explorer-nav">
          <div class="explorer-nav-bar">
            ${
              projects.length > 1
                ? `<div class="preset-pills" id="todo-project-pills">
                    <button class="preset-btn todo-proj-btn ${activeProject === "all" ? "is-active" : ""}" data-proj="all">All (${allItems.length})</button>
                    ${projects
                      .slice(0, 8)
                      .map(
                        (p) =>
                          `<button class="preset-btn todo-proj-btn ${activeProject === p ? "is-active" : ""}" data-proj="${esc(p)}">${esc(p)}</button>`
                      )
                      .join("")}
                  </div>`
                : ""
            }
            <div class="explorer-filter-row">
              <input id="todo-filter" class="explorer-search" type="text" value="${esc(localFilter)}" placeholder="Filter todos by project, filename, or summary..." />
            </div>
          </div>
          <div id="todos-nav-list" class="explorer-nav-list"></div>
        </div>
        <div id="todos-preview-pane" class="miller-preview explorer-preview">
          <div class="empty-box">Select a todo to preview or click + New Todo to create one.</div>
        </div>
      </div>
    </div>
  `;

  const listEl = document.getElementById("todos-nav-list");
  const previewPane = document.getElementById("todos-preview-pane");

  async function archiveTodo(filePath, label) {
    try {
      const res = await apiPost("/api/todos/archive", { file_path: filePath });
      if (res.ok) {
        showToast(`Archived ${label} → .archive/`, { variant: "ok", ttl: 2600 });
        await loadTodosView();
      } else {
        showToast(res.error || "Archive failed", { variant: "err", ttl: 3500 });
      }
    } catch (err) {
      showToast(`Archive failed: ${err.message}`, { variant: "err", ttl: 3500 });
    }
  }

  function openTodoPreview(item) {
    const fpath = item.file_path || item.filepath || "";
    if (!fpath) return;
    selectedPath = fpath;
    listEl.querySelectorAll(".nav-item").forEach((el) => {
      el.classList.toggle("is-selected", el.dataset.path === fpath);
    });
    const bannerHtml = `
      <div class="meta-banner-top">
        <span class="pill accent">#${esc(item.order)}</span>
        <strong>${esc(item.project || "Root")}</strong>
        <span class="muted">${esc(item.filename)}</span>
        <button type="button" class="tool-btn ok todo-preview-archive" data-path="${esc(fpath)}" title="Move completed todo to .archive/">✓ Archive</button>
      </div>
    `;
    loadSplitPreview(previewPane, fpath, {
      bannerHtml,
      onAfterRender: (pane) => {
        pane.querySelector(".todo-preview-archive")?.addEventListener("click", () => {
          archiveTodo(fpath, item.filename);
        });
      },
    });
  }

  function getFiltered() {
    const q = localFilter.trim().toLowerCase();
    return allItems.filter((t) => {
      if (activeProject !== "all" && (t.project || "Root") !== activeProject) return false;
      if (!q) return true;
      return (
        (t.project || "").toLowerCase().includes(q) ||
        (t.filename || "").toLowerCase().includes(q) ||
        (t.summary || "").toLowerCase().includes(q)
      );
    });
  }

  function renderNav() {
    const items = getFiltered();
    if (!items.length) {
      listEl.innerHTML = '<div class="empty-box">No todo files match this filter.</div>';
      return;
    }
    listEl.innerHTML = items
      .map((t) => {
        const fpath = t.file_path || t.filepath || "";
        return `
          <div class="nav-item todo-nav-item ${fpath === selectedPath ? "is-selected" : ""}" data-path="${esc(fpath)}">
            <div class="nav-item-top">
              <div class="row-left">
                <span class="pill accent">#${esc(t.order)}</span>
                <span class="doc-item-title">${esc(t.summary || t.filename)}</span>
              </div>
              <div class="nav-item-badges">
                <button type="button" class="tool-btn todo-row-edit" data-path="${esc(fpath)}" title="Edit in nvim">nvim</button>
                <button type="button" class="tool-btn ok todo-row-archive" data-path="${esc(fpath)}" data-name="${esc(t.filename)}" title="Archive todo">✓</button>
              </div>
            </div>
            <div class="nav-item-sub muted">${esc(t.project || "Root")} / ${esc(t.filename)}</div>
          </div>`;
      })
      .join("");

    const byPath = new Map(items.map((t) => [t.file_path || t.filepath || "", t]));
    listEl.querySelectorAll(".todo-nav-item").forEach((el) => {
      el.addEventListener("click", (e) => {
        if (e.target.closest(".todo-row-edit") || e.target.closest(".todo-row-archive")) return;
        const item = byPath.get(el.dataset.path);
        if (item) openTodoPreview(item);
      });
      el.addEventListener("dblclick", () => {
        if (el.dataset.path) openExternal(el.dataset.path, "editor");
      });
    });
    listEl.querySelectorAll(".todo-row-edit").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        if (btn.dataset.path) openExternal(btn.dataset.path, "editor");
      });
    });
    listEl.querySelectorAll(".todo-row-archive").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        if (btn.dataset.path) archiveTodo(btn.dataset.path, btn.dataset.name || "todo");
      });
    });
  }

  // Create bar handlers
  const createBar = document.getElementById("todo-create-bar");
  const titleInput = document.getElementById("todo-new-title");
  document.getElementById("todo-toggle-create")?.addEventListener("click", () => {
    createBar.hidden = !createBar.hidden;
    if (!createBar.hidden) titleInput?.focus();
  });
  document.getElementById("todo-create-cancel")?.addEventListener("click", () => {
    createBar.hidden = true;
  });
  const submitCreate = async () => {
    const title = titleInput?.value.trim() || "";
    const order = Number(document.getElementById("todo-new-order")?.value || 10);
    const ext = document.getElementById("todo-new-ext")?.value || "rst";
    if (!title) {
      showToast("Enter a todo title", { variant: "err", ttl: 1800 });
      titleInput?.focus();
      return;
    }
    try {
      const res = await apiPost("/api/todos/create", {
        path: tab.path,
        title,
        order: Number.isFinite(order) ? order : 10,
        ext,
      });
      if (res.ok) {
        showToast(`Created ${res.filename}`, { variant: "ok", ttl: 2400 });
        createBar.hidden = true;
        await loadTodosView();
      } else {
        showToast(res.error || "Create failed", { variant: "err", ttl: 3500 });
      }
    } catch (err) {
      showToast(`Create failed: ${err.message}`, { variant: "err", ttl: 3500 });
    }
  };
  document.getElementById("todo-create-submit")?.addEventListener("click", submitCreate);
  titleInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      submitCreate();
    }
  });

  document.getElementById("todo-refresh-btn")?.addEventListener("click", () => loadTodosView());
  view.querySelectorAll(".todo-proj-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeProject = btn.dataset.proj;
      tab.todoProject = activeProject;
      view.querySelectorAll(".todo-proj-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
      renderNav();
      const first = getFiltered()[0];
      if (first) openTodoPreview(first);
    });
  });
  document.getElementById("todo-filter")?.addEventListener("input", (e) => {
    localFilter = e.target.value;
    renderNav();
  });

  renderNav();
  const initial = getFiltered()[0];
  if (initial) openTodoPreview(initial);
}
