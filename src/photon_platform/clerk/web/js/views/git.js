/** Interactive Git Status, Diff, Branch & Commit Workbench. */

import { apiGet, apiPost, esc, basename } from "../state.js";
import { activeTab, renderChrome } from "../tabs.js";
import { runRegisteredAction } from "../actions.js";

// ---- 4. Git View ----
export async function loadGitView() {
  const tab = activeTab();
  const [inspect, diffRes, branchRes] = await Promise.all([
    apiGet(`/api/inspect?path=${encodeURIComponent(tab.path)}`),
    apiPost("/api/actions/run", { path: tab.path, action_id: "git.status_diff", params: {} }).catch(() => null),
    apiPost("/api/actions/run", { path: tab.path, action_id: "git.branches", params: {} }).catch(() => null),
  ]);
  renderChrome(inspect.context);
  const view = document.getElementById("git-view");

  if (!diffRes || !diffRes.ok) {
    view.innerHTML = `
      <div class="empty-box">
        Git inspection is available inside a git repository (current level: <strong>${esc(inspect.context.level)}</strong>).
      </div>
    `;
    return;
  }

  const colorizedDiff = (diffRes.stdout || "(working tree clean)")
    .split("\n")
    .map((line) => {
      if (line.startsWith("+") && !line.startsWith("+++")) return `<span class="diff-add">${esc(line)}</span>`;
      if (line.startsWith("-") && !line.startsWith("---")) return `<span class="diff-del">${esc(line)}</span>`;
      if (line.startsWith("@@") || line.startsWith("diff ")) return `<span class="diff-hunk">${esc(line)}</span>`;
      return esc(line);
    })
    .join("\n");

  view.innerHTML = `
    <div class="dash-header">
      <div>
        <h1 class="dash-title">Git Status &amp; Diff — ${esc(basename(inspect.context.project_root || tab.path))}</h1>
        <p class="dash-subtitle">${esc(diffRes.summary || "")}</p>
      </div>
      <div class="toolbar-group">
        <button id="git-rollup-btn" class="pill-btn accent">Rollup Readiness Check</button>
        <button id="git-large-btn" class="pill-btn">Scan Large Files</button>
      </div>
    </div>
    ${branchRes?.stdout ? `<div class="section-heading"><span>Branches</span></div><pre class="diff-block">${esc(branchRes.stdout)}</pre>` : ""}
    <div class="section-heading"><span>Status &amp; Working Diff</span></div>
    <pre class="diff-block">${colorizedDiff}</pre>
  `;

  document.getElementById("git-rollup-btn")?.addEventListener("click", () => runRegisteredAction("curate.rollup_check"));
  document.getElementById("git-large-btn")?.addEventListener("click", () => runRegisteredAction("git.large_files"));
}
