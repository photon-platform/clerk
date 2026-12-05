/** Split-pane Ordered Todos Workbench. */

import { state, apiGet, esc, parentPath } from "../state.js";
import { activeTab, navigateTo, renderChrome } from "../tabs.js";
import { openExternal } from "../actions.js";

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
  let items = state.todosData?.items || [];
  if (tab.filter) {
    const q = tab.filter.toLowerCase();
    items = items.filter(
      (t) =>
        (t.project || "").toLowerCase().includes(q) ||
        (t.filename || "").toLowerCase().includes(q) ||
        (t.summary || "").toLowerCase().includes(q)
    );
  }
  view.innerHTML = `
    <div class="dash-header">
      <div>
        <h1 class="dash-title">Ordered Todos (${items.length})</h1>
        <p class="dash-subtitle">Scope: ${esc(state.todosData?.root || tab.path)}</p>
      </div>
    </div>
    ${
      items.length === 0
        ? '<div class="empty-box">No todo files found in this scope.</div>'
        : items
            .map(
              (t) => `
          <div class="todo-item" data-path="${esc(t.filepath || "")}">
            <div>
              <div><span class="pill accent">#${esc(t.order)}</span> <strong>${esc(t.project)}</strong> / ${esc(t.filename)}</div>
              <div class="muted" style="margin-top:4px;">${esc(t.summary || "")}</div>
            </div>
            <button class="tool-btn todo-edit" data-path="${esc(t.filepath || "")}">nvim</button>
          </div>`
            )
            .join("")
    }
  `;
  view.querySelectorAll(".todo-item").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (e.target.classList.contains("todo-edit")) {
        openExternal(e.target.dataset.path, "editor");
      } else if (el.dataset.path) {
        navigateTo(parentPath(el.dataset.path), { mode: "files", selectPath: el.dataset.path });
      }
    });
  });
}
