/** Interactive Split-Pane Git Status, Diff, Stage, Commit, Branch & Stash Workbench. */

import {
  apiGet,
  apiPost,
  esc,
  basename,
  parentPath,
  showToast,
} from "../state.js";
import { activeTab, navigateTo, renderChrome } from "../tabs.js";
import { openExternal, runRegisteredAction } from "../actions.js";
import { openInputModal } from "../modals.js";

let gitDiffSeq = 0;

function colorizeUnifiedDiff(text) {
  if (!text || !text.trim()) {
    return '<span class="muted">(no diff)</span>';
  }
  return text
    .split("\n")
    .map((line) => {
      if (line.startsWith("+++") || line.startsWith("---")) {
        return `<span class="diff-file">${esc(line)}</span>`;
      }
      if (line.startsWith("+")) return `<span class="diff-add">${esc(line)}</span>`;
      if (line.startsWith("-")) return `<span class="diff-del">${esc(line)}</span>`;
      if (line.startsWith("@@") || line.startsWith("diff --git")) {
        return `<span class="diff-hunk">${esc(line)}</span>`;
      }
      return esc(line);
    })
    .join("\n");
}

function statusPillClass(code) {
  if (code.includes("?")) return "info";
  if (code.includes("D")) return "err";
  if (code.includes("A")) return "ok";
  return "warn";
}

// ---- 4. Interactive Git Workbench ----
export async function loadGitView() {
  const tab = activeTab();
  const [inspect, wb] = await Promise.all([
    apiGet(`/api/inspect?path=${encodeURIComponent(tab.path)}`),
    apiGet(`/api/git/workbench?path=${encodeURIComponent(tab.path)}`).catch(() => ({ ok: false })),
  ]);
  renderChrome(inspect.context);
  const view = document.getElementById("git-view");

  if (!wb || !wb.ok) {
    view.innerHTML = `
      <div class="empty-box">
        Git workbench is available inside a git repository (current level: <strong>${esc(inspect.context.level)}</strong>).
      </div>
    `;
    return;
  }

  const repoRoot = wb.repo_root;
  let activeSubtab = tab.gitSubtab || "changes";
  let filterText = "";
  let selectedItem = null; // { kind: "file"|"commit", rel_path?, staged?, hash?, abs_path? }

  const stagedFiles = (wb.files || []).filter((f) => f.staged);
  const unstagedFiles = (wb.files || []).filter((f) => f.unstaged);
  const untrackedFiles = (wb.files || []).filter((f) => f.untracked);
  const totalChanges = stagedFiles.length + unstagedFiles.length + untrackedFiles.length;

  const branchOpts = (wb.branches || [])
    .map(
      (b) =>
        `<option value="${esc(b.name)}" ${b.current ? "selected" : ""}>${esc(b.name)}${b.track ? ` ${esc(b.track)}` : ""}</option>`
    )
    .join("");

  const syncMeta = [
    wb.upstream ? `<span class="pill">${esc(wb.upstream)}</span>` : "",
    wb.ahead ? `<span class="pill ok">↑${wb.ahead}</span>` : "",
    wb.behind ? `<span class="pill warn">↓${wb.behind}</span>` : "",
    wb.stashes?.length ? `<span class="pill info">${wb.stashes.length} stash</span>` : "",
  ]
    .filter(Boolean)
    .join("");

  view.innerHTML = `
    <div class="explorer-shell">
      <div class="explorer-top">
        <div class="dash-header" style="margin-bottom:8px;">
          <div>
            <h1 class="dash-title" style="font-size:16px;">
              Git Workbench — ${esc(wb.repo_name)}
              <span class="pill ${wb.is_dirty ? "warn" : "ok"}">${wb.is_dirty ? `${wb.files.length} changed` : "clean"}</span>
            </h1>
            <div class="pill-row" style="margin-top:5px;">
              <select id="git-branch-select" class="tool-select" title="Switch local branch">${branchOpts || `<option>${esc(wb.branch)}</option>`}</select>
              <button id="git-new-branch" class="tool-btn" title="Create and switch to new branch">+ Branch</button>
              ${syncMeta}
            </div>
          </div>
          <div class="toolbar-group">
            <button id="git-stage-all" class="pill-btn ok" ${!wb.is_dirty ? "disabled" : ""} title="Stage all changes (git add -A)">+ Stage All</button>
            <button id="git-unstage-all" class="pill-btn" ${stagedFiles.length === 0 ? "disabled" : ""} title="Unstage all staged changes">− Unstage All</button>
            <button id="git-stash-push" class="pill-btn" ${!wb.is_dirty ? "disabled" : ""} title="Stash working tree changes">Stash</button>
            ${wb.stashes?.length ? `<button id="git-stash-pop" class="pill-btn info" title="Pop latest stash (${esc(wb.stashes[0].message)})">Pop Stash</button>` : ""}
            <button id="git-pull-btn" class="pill-btn" title="git pull --ff-only">Pull</button>
            <button id="git-push-btn" class="pill-btn" title="git push">Push</button>
            <button id="git-rollup-btn" class="pill-btn accent">Rollup Check</button>
            <button id="git-large-btn" class="pill-btn">Large Files</button>
          </div>
        </div>
        <div class="git-commit-bar">
          <input id="git-commit-msg" class="explorer-search" type="text" placeholder="Commit message for ${stagedFiles.length} staged file(s)..." />
          <button id="git-commit-btn" class="pill-btn accent" ${stagedFiles.length === 0 ? "disabled" : ""}>Commit (${stagedFiles.length})</button>
        </div>
      </div>

      <div class="split-explorer">
        <div class="explorer-nav">
          <div class="explorer-nav-bar">
            <div class="preset-pills">
              <button class="preset-btn git-tab ${activeSubtab === "changes" ? "is-active" : ""}" data-tab="changes">Changes (${totalChanges})</button>
              <button class="preset-btn git-tab ${activeSubtab === "commits" ? "is-active" : ""}" data-tab="commits">Commits (${(wb.commits || []).length})</button>
            </div>
            <div class="explorer-filter-row">
              <input id="git-filter" class="explorer-search" type="text" placeholder="Filter files or commits..." />
            </div>
          </div>
          <div id="git-nav-list" class="explorer-nav-list"></div>
        </div>
        <div id="git-diff-pane" class="miller-preview explorer-preview">
          <div class="empty-box">${wb.is_dirty ? "Select a changed file or commit to inspect diff" : "Working tree clean — switch to Commits to inspect history"}</div>
        </div>
      </div>
    </div>
  `;

  const listEl = document.getElementById("git-nav-list");
  const diffPane = document.getElementById("git-diff-pane");

  async function runGitAction(endpoint, payload, okFallback) {
    try {
      const res = await apiPost(endpoint, payload);
      if (res.ok) {
        showToast(res.summary || okFallback, { variant: "ok", ttl: 2400 });
        await loadGitView();
      } else {
        showToast(res.error || res.stderr || "Git operation failed", { variant: "err", ttl: 4500 });
      }
    } catch (err) {
      showToast(`Git error: ${err.message}`, { variant: "err", ttl: 4500 });
    }
  }

  async function loadDiffForSelection(sel) {
    selectedItem = sel;
    const seq = ++gitDiffSeq;
    diffPane.innerHTML = '<div class="empty-box">Loading diff...</div>';
    try {
      let data;
      if (sel.kind === "commit") {
        data = await apiGet(
          `/api/git/diff?path=${encodeURIComponent(repoRoot)}&commit=${encodeURIComponent(sel.hash)}`
        );
      } else {
        data = await apiGet(
          `/api/git/diff?path=${encodeURIComponent(repoRoot)}&rel_path=${encodeURIComponent(sel.rel_path)}&staged=${sel.staged ? "true" : "false"}`
        );
      }
      if (seq !== gitDiffSeq) return;
      if (!data.ok) {
        diffPane.innerHTML = `<div class="empty-box">${esc(data.error || "Diff unavailable")}</div>`;
        return;
      }

      if (sel.kind === "commit") {
        diffPane.innerHTML = `
          <div class="preview-header">
            <div class="preview-title-group">
              <span class="pill accent">${esc(sel.short || sel.hash.slice(0, 7))}</span>
              <strong>${esc(sel.subject || "")}</strong>
              <span class="muted">${esc(sel.author || "")} · ${esc(sel.date || "")}</span>
            </div>
          </div>
          <div class="preview-body">
            <pre class="diff-block">${colorizeUnifiedDiff(data.diff)}</pre>
          </div>
        `;
      } else {
        const badge = sel.staged ? "Staged" : sel.untracked ? "Untracked" : "Working Tree";
        diffPane.innerHTML = `
          <div class="preview-header">
            <div class="preview-title-group">
              <span class="pill ${sel.staged ? "ok" : sel.untracked ? "info" : "warn"}">${badge}</span>
              <strong>${esc(sel.rel_path)}</strong>
            </div>
            <div class="toolbar-group">
              ${
                sel.staged
                  ? `<button id="diff-unstage-btn" class="tool-btn">− Unstage</button>`
                  : `<button id="diff-stage-btn" class="tool-btn ok">+ Stage</button>`
              }
              ${
                !sel.staged && !sel.untracked
                  ? `<button id="diff-discard-btn" class="tool-btn err">↺ Discard</button>`
                  : ""
              }
              <button id="diff-files-btn" class="tool-btn">Files</button>
              <button id="diff-edit-btn" class="tool-btn accent">nvim</button>
            </div>
          </div>
          <div class="preview-body">
            <pre class="diff-block">${colorizeUnifiedDiff(data.diff)}</pre>
          </div>
        `;
        document.getElementById("diff-stage-btn")?.addEventListener("click", () =>
          runGitAction("/api/git/stage", { path: repoRoot, paths: [sel.rel_path] }, `Staged ${sel.rel_path}`)
        );
        document.getElementById("diff-unstage-btn")?.addEventListener("click", () =>
          runGitAction("/api/git/unstage", { path: repoRoot, paths: [sel.rel_path] }, `Unstaged ${sel.rel_path}`)
        );
        document.getElementById("diff-discard-btn")?.addEventListener("click", () => {
          openInputModal({
            title: "Discard Working Edits",
            desc: `Type DISCARD to revert unstaged edits in ${sel.rel_path}:`,
            value: "",
            placeholder: "DISCARD",
            onConfirm: (val) => {
              if (val.trim().toUpperCase() === "DISCARD") {
                runGitAction("/api/git/discard", { path: repoRoot, rel_path: sel.rel_path }, `Discarded ${sel.rel_path}`);
              } else {
                showToast("Discard cancelled", { ttl: 1600 });
              }
            },
          });
        });
        document.getElementById("diff-files-btn")?.addEventListener("click", () => {
          if (data.abs_path) navigateTo(parentPath(data.abs_path), { mode: "files", selectPath: data.abs_path });
        });
        document.getElementById("diff-edit-btn")?.addEventListener("click", () => {
          if (data.abs_path) openExternal(data.abs_path, "editor");
        });
      }
    } catch (err) {
      if (seq !== gitDiffSeq) return;
      diffPane.innerHTML = `<div class="empty-box">Diff failed: ${esc(err.message)}</div>`;
    }
  }

  function renderFileGroup(title, items, { staged = false, untracked = false } = {}) {
    if (!items.length) return "";
    const rows = items
      .map((f) => {
        const key = `${staged ? "S" : untracked ? "U" : "W"}:${f.path}`;
        const isSel =
          selectedItem &&
          selectedItem.kind === "file" &&
          selectedItem.rel_path === f.path &&
          Boolean(selectedItem.staged) === staged;
        const code = staged ? f.index_status : untracked ? "?" : f.worktree_status;
        return `
          <div class="nav-item git-file-item ${isSel ? "is-selected" : ""}" data-key="${esc(key)}" data-rel="${esc(f.path)}" data-abs="${esc(f.abs_path)}" data-staged="${staged ? "1" : "0"}" data-untracked="${untracked ? "1" : "0"}">
            <div class="nav-item-top">
              <div class="row-left">
                <span class="pill ${statusPillClass(code)}">${esc(code)}</span>
                <span class="row-name">${esc(basename(f.path))}</span>
              </div>
              <div class="git-file-actions">
                ${
                  staged
                    ? `<button type="button" class="tool-btn git-row-unstage" data-rel="${esc(f.path)}" title="Unstage">−</button>`
                    : `<button type="button" class="tool-btn ok git-row-stage" data-rel="${esc(f.path)}" title="Stage">+</button>`
                }
              </div>
            </div>
            <div class="nav-item-sub muted">${esc(f.path)}</div>
          </div>`;
      })
      .join("");
    return `
      <div class="pkg-group">
        <div class="pkg-group-header">
          <span class="pkg-group-title">${esc(title)} (${items.length})</span>
        </div>
        ${rows}
      </div>`;
  }

  function renderNavList() {
    const q = filterText.trim().toLowerCase();

    if (activeSubtab === "changes") {
      const matchFile = (f) => !q || f.path.toLowerCase().includes(q);
      const html =
        renderFileGroup("Staged Changes", stagedFiles.filter(matchFile), { staged: true }) +
        renderFileGroup("Unstaged Changes", unstagedFiles.filter(matchFile), { staged: false }) +
        renderFileGroup("Untracked Files", untrackedFiles.filter(matchFile), { staged: false, untracked: true });

      listEl.innerHTML =
        html ||
        `<div class="empty-box">${q ? "No matching changed files." : "Working tree clean."}</div>`;

      listEl.querySelectorAll(".git-file-item").forEach((el) => {
        el.addEventListener("click", (e) => {
          if (e.target.closest(".git-file-actions")) return;
          listEl.querySelectorAll(".nav-item").forEach((n) => n.classList.toggle("is-selected", n === el));
          loadDiffForSelection({
            kind: "file",
            rel_path: el.dataset.rel,
            abs_path: el.dataset.abs,
            staged: el.dataset.staged === "1",
            untracked: el.dataset.untracked === "1",
          });
        });
        el.addEventListener("dblclick", () => {
          if (el.dataset.abs) openExternal(el.dataset.abs, "editor");
        });
      });

      listEl.querySelectorAll(".git-row-stage").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          runGitAction("/api/git/stage", { path: repoRoot, paths: [btn.dataset.rel] }, `Staged ${btn.dataset.rel}`);
        });
      });
      listEl.querySelectorAll(".git-row-unstage").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          runGitAction("/api/git/unstage", { path: repoRoot, paths: [btn.dataset.rel] }, `Unstaged ${btn.dataset.rel}`);
        });
      });
      return;
    }

    // Commits subtab
    const commits = (wb.commits || []).filter(
      (c) =>
        !q ||
        c.subject.toLowerCase().includes(q) ||
        c.short.toLowerCase().includes(q) ||
        c.author.toLowerCase().includes(q)
    );
    listEl.innerHTML =
      commits
        .map((c) => {
          const isSel = selectedItem?.kind === "commit" && selectedItem.hash === c.hash;
          return `
            <div class="nav-item git-commit-item ${isSel ? "is-selected" : ""}" data-hash="${esc(c.hash)}" data-short="${esc(c.short)}" data-subject="${esc(c.subject)}" data-author="${esc(c.author)}" data-date="${esc(c.date)}">
              <div class="nav-item-top">
                <div class="row-left">
                  <span class="mini-badge cls">${esc(c.short)}</span>
                  <span class="doc-item-title">${esc(c.subject)}</span>
                </div>
                <span class="muted">${esc(c.date)}</span>
              </div>
              <div class="nav-item-sub muted">${esc(c.author)}</div>
            </div>`;
        })
        .join("") || '<div class="empty-box">No commits yet.</div>';

    listEl.querySelectorAll(".git-commit-item").forEach((el) => {
      el.addEventListener("click", () => {
        listEl.querySelectorAll(".nav-item").forEach((n) => n.classList.toggle("is-selected", n === el));
        loadDiffForSelection({
          kind: "commit",
          hash: el.dataset.hash,
          short: el.dataset.short,
          subject: el.dataset.subject,
          author: el.dataset.author,
          date: el.dataset.date,
        });
      });
    });
  }

  // Bind toolbar actions
  document.getElementById("git-branch-select")?.addEventListener("change", (e) => {
    const nextBranch = e.target.value;
    if (nextBranch && nextBranch !== wb.branch) {
      runGitAction("/api/git/checkout", { path: repoRoot, branch: nextBranch, create: false }, `Switched to ${nextBranch}`);
    }
  });
  document.getElementById("git-new-branch")?.addEventListener("click", () => {
    openInputModal({
      title: "Create Git Branch",
      desc: `Create and checkout a new branch in ${wb.repo_name}`,
      value: "",
      placeholder: "feature/my-work",
      onConfirm: (name) => {
        if (name.trim()) {
          runGitAction("/api/git/checkout", { path: repoRoot, branch: name.trim(), create: true }, `Created ${name.trim()}`);
        }
      },
    });
  });
  document.getElementById("git-stage-all")?.addEventListener("click", () =>
    runGitAction("/api/git/stage", { path: repoRoot, all_files: true }, "Staged all changes")
  );
  document.getElementById("git-unstage-all")?.addEventListener("click", () =>
    runGitAction("/api/git/unstage", { path: repoRoot, all_files: true }, "Unstaged all changes")
  );
  document.getElementById("git-stash-push")?.addEventListener("click", () =>
    runGitAction("/api/git/stash", { path: repoRoot, action: "push" }, "Stashed changes")
  );
  document.getElementById("git-stash-pop")?.addEventListener("click", () =>
    runGitAction("/api/git/stash", { path: repoRoot, action: "pop" }, "Popped stash")
  );
  document.getElementById("git-pull-btn")?.addEventListener("click", () =>
    runGitAction("/api/git/sync", { path: repoRoot, action: "pull" }, "Pulled updates")
  );
  document.getElementById("git-push-btn")?.addEventListener("click", () =>
    runGitAction("/api/git/sync", { path: repoRoot, action: "push" }, "Pushed commits")
  );
  document.getElementById("git-rollup-btn")?.addEventListener("click", () =>
    runRegisteredAction("curate.rollup_check")
  );
  document.getElementById("git-large-btn")?.addEventListener("click", () =>
    runRegisteredAction("git.large_files")
  );

  const commitInput = document.getElementById("git-commit-msg");
  const doCommit = () => {
    const msg = commitInput?.value.trim() || "";
    if (!msg) {
      showToast("Enter a commit message first", { variant: "err", ttl: 2000 });
      commitInput?.focus();
      return;
    }
    runGitAction("/api/git/commit", { path: repoRoot, message: msg }, "Committed staged changes");
  };
  document.getElementById("git-commit-btn")?.addEventListener("click", doCommit);
  commitInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      doCommit();
    }
  });

  view.querySelectorAll(".git-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeSubtab = btn.dataset.tab;
      tab.gitSubtab = activeSubtab;
      view.querySelectorAll(".git-tab").forEach((b) => b.classList.toggle("is-active", b === btn));
      renderNavList();
      const first = listEl.querySelector(".nav-item");
      if (first) first.click();
    });
  });

  document.getElementById("git-filter")?.addEventListener("input", (e) => {
    filterText = e.target.value;
    renderNavList();
  });

  // Auto-switch to Commits if working tree is completely clean
  if (totalChanges === 0 && (wb.commits || []).length > 0 && !tab.gitSubtab) {
    activeSubtab = "commits";
    view.querySelectorAll(".git-tab").forEach((b) => b.classList.toggle("is-active", b.dataset.tab === "commits"));
  }

  renderNavList();
  const firstRow = listEl.querySelector(".nav-item");
  if (firstRow) firstRow.click();
}
