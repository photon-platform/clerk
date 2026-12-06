"""Built-in Clerk actions (git, curate, init, log, track, agents, fs)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

from ..agents.registry import check_status as agents_check_status
from ..agents.registry import sync_links as agents_sync_links
from ..census import scan_repo
from ..config import DEFAULT_IGNORE_DIRS
from ..context import Context
from ..fs import flatten_tree, trash_paths
from ..init.progenitor import ARCHETYPES as INIT_ARCHETYPES
from ..init.progenitor import create_project
from ..log.logger import create_log_entry
from ..track.core import _get_summary, get_todos
from .registry import ActionRegistry, ActionResult, ActionSpec

__all__ = ["register_builtin_actions"]

_ALL_PROJECT_LEVELS = frozenset({"repo", "subtree", "file"})


def _repo_root(ctx: Context) -> Path:
    return ctx.project_root or (ctx.path.parent if ctx.path.is_file() else ctx.path)


def _run_git(root: Path, args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(
        ["git", "--no-optional-locks", *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _handle_git_status_diff(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    root = _repo_root(ctx)
    include_diff = bool(params.get("include_diff", False))
    rc_st, st_out, st_err = _run_git(root, ["status", "--short", "--branch"])
    if rc_st != 0:
        return ActionResult(
            ok=False,
            action_id="git.status_diff",
            path=str(root),
            dry_run=dry_run,
            error=st_err.strip() or "git status failed",
        )
    _, stat_out, _ = _run_git(root, ["diff", "--stat"])
    _, staged_stat, _ = _run_git(root, ["diff", "--cached", "--stat"])

    data: dict[str, Any] = {
        "status_lines": st_out.splitlines(),
        "diff_stat": stat_out.strip(),
        "staged_diff_stat": staged_stat.strip(),
    }
    if include_diff:
        _, full_diff, _ = _run_git(root, ["diff"])
        data["diff"] = full_diff[:30000]

    changed = max(0, len(data["status_lines"]) - 1)
    return ActionResult(
        ok=True,
        action_id="git.status_diff",
        path=str(root),
        dry_run=dry_run,
        summary=f"{changed} changed entries in {root.name}",
        data=data,
    )


def _handle_git_branches(ctx: Context, _params: dict[str, Any], dry_run: bool) -> ActionResult:
    root = _repo_root(ctx)
    rc, out, err = _run_git(root, ["branch", "--format=%(HEAD)|%(refname:short)|%(upstream:short)"])
    if rc != 0:
        return ActionResult(
            ok=False,
            action_id="git.branches",
            path=str(root),
            dry_run=dry_run,
            error=err.strip() or "git branch failed",
        )
    branches = []
    active = None
    for line in out.splitlines():
        head, name, upstream = (line.split("|", 2) + ["", "", ""])[:3]
        is_active = head.strip() == "*"
        if is_active:
            active = name
        branches.append({"name": name, "active": is_active, "upstream": upstream or None})
    return ActionResult(
        ok=True,
        action_id="git.branches",
        path=str(root),
        dry_run=dry_run,
        summary=f"{len(branches)} branches (active: {active or '-'})",
        data={"active": active, "branches": branches},
    )


def _handle_git_large_files(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    root = _repo_root(ctx)
    max_mb = int(params.get("max_mb", 50))
    threshold = max(1, max_mb) * 1024 * 1024
    oversized: list[dict[str, Any]] = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in DEFAULT_IGNORE_DIRS and d != ".git"]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            try:
                size = fpath.stat().st_size
            except OSError:
                continue
            if size >= threshold:
                oversized.append(
                    {
                        "path": str(fpath.relative_to(root)),
                        "size_bytes": size,
                        "size_mb": round(size / (1024 * 1024), 2),
                    }
                )

    oversized.sort(key=lambda item: -item["size_bytes"])
    return ActionResult(
        ok=len(oversized) == 0,
        action_id="git.large_files",
        path=str(root),
        dry_run=dry_run,
        summary=(
            f"No files >= {max_mb} MiB found"
            if not oversized
            else f"Found {len(oversized)} file(s) >= {max_mb} MiB"
        ),
        data={"max_mb": max_mb, "oversized": oversized},
    )


def _handle_curate_rollup_check(
    ctx: Context, _params: dict[str, Any], dry_run: bool
) -> ActionResult:
    """Audit repository readiness against ``skills/clerk-rollup/SKILL.md`` gates."""
    root = _repo_root(ctx)
    snap = scan_repo(root, org_name=ctx.org_name)

    changelog_version = None
    changelog_path = root / "CHANGELOG.rst"
    if changelog_path.is_file():
        txt = changelog_path.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"^(\d+\.\d+\.\d+)\s*\n[-=~]{3,}", txt, re.MULTILINE)
        if m:
            changelog_version = m.group(1)

    checks: list[dict[str, Any]] = [
        {
            "check": "feature_branch",
            "ok": bool(snap.branch and snap.branch not in {"main", "master"}),
            "detail": f"branch={snap.branch}",
        },
        {
            "check": "working_tree_clean",
            "ok": not snap.is_dirty,
            "detail": f"dirty_count={snap.dirty_count}",
        },
        {
            "check": "docs_fresh",
            "ok": snap.docs_status in {"fresh", "none"},
            "detail": f"docs_status={snap.docs_status}",
        },
        {
            "check": "version_vs_changelog",
            "ok": not snap.version or changelog_version == snap.version,
            "detail": f"pkg={snap.version or '-'}, changelog={changelog_version or '-'}, tag={snap.latest_tag or '-'}",
        },
    ]
    all_ok = all(c["ok"] for c in checks)
    return ActionResult(
        ok=all_ok,
        action_id="curate.rollup_check",
        path=str(root),
        dry_run=dry_run,
        summary="Ready for rollup" if all_ok else "Rollup prerequisites need attention",
        data={
            "version": snap.version,
            "changelog_version": changelog_version,
            "latest_tag": snap.latest_tag,
            "branch": snap.branch,
            "docs_status": snap.docs_status,
            "checks": checks,
        },
    )


def _handle_clerk_log(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    root = _repo_root(ctx)
    title = str(params["title"])
    excerpt = str(params.get("excerpt", ""))
    tags = params.get("tags", [])
    category = str(params.get("category", ""))
    image = str(params.get("image", ""))
    author = str(params.get("author", "phi ARCHITECT"))

    if dry_run:
        return ActionResult(
            ok=True,
            action_id="clerk.log",
            path=str(root),
            dry_run=True,
            summary=f"[dry-run] Would create log entry '{title}' under {root / 'docsrc' / 'log'}",
            data={"title": title, "tags": tags, "category": category},
        )

    created = create_log_entry(
        project_root=root,
        title=title,
        excerpt=excerpt,
        tags=tags,
        category=category,
        image=image,
        author=author,
    )
    return ActionResult(
        ok=True,
        action_id="clerk.log",
        path=str(root),
        dry_run=False,
        summary=f"Created log entry: {created}",
        data={"log_file": created, "title": title},
    )


def _handle_clerk_init(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    parent = ctx.org_root or (ctx.path if ctx.path.is_dir() else ctx.path.parent)
    project_name = str(params["project_name"])
    archetype = str(params.get("archetype", "code"))
    org = str(params.get("org") or ctx.org_name or parent.name)
    namespace = org.replace("-", "_")
    package_name = project_name.replace("-", "_")
    author = str(params.get("author", "phi ARCHITECT"))
    description = params.get("description")
    git_init = bool(params.get("git_init", True))
    target_dir = parent / project_name

    if dry_run:
        return ActionResult(
            ok=True,
            action_id="clerk.init",
            path=str(parent),
            dry_run=True,
            summary=f"[dry-run] Would scaffold {archetype} repo at {target_dir}",
            data={
                "target": str(target_dir),
                "org": org,
                "archetype": archetype,
                "git_init": git_init,
            },
        )

    created = create_project(
        github_id=org,
        package_namespace=namespace,
        github_repo_id=project_name,
        package_name=package_name,
        author=author,
        description=str(description) if description else None,
        path=parent,
        archetype=archetype,
        edition_slug=params.get("edition_slug"),
        book_title=params.get("book_title"),
        book_author=params.get("book_author"),
        git_init=git_init,
    )
    if created is None:
        return ActionResult(
            ok=False,
            action_id="clerk.init",
            path=str(parent),
            dry_run=False,
            error=f"Project creation failed or destination exists: {target_dir}",
        )
    return ActionResult(
        ok=True,
        action_id="clerk.init",
        path=str(created),
        dry_run=False,
        summary=f"Scaffolded {archetype} project at {created}",
        data={"project_path": str(created), "archetype": archetype, "org": org},
    )


def _handle_clerk_track(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    base = ctx.path if ctx.path.is_dir() else ctx.path.parent
    group = bool(params.get("group", True))
    todos_map = get_todos(base)

    enriched_grouped: dict[str, list[dict[str, Any]]] = {}
    flat: list[dict[str, Any]] = []
    for proj, items in sorted(todos_map.items()):
        enriched_list: list[dict[str, Any]] = []
        for item in sorted(items, key=lambda x: x["order"]):
            copy_item = dict(item)
            copy_item["project"] = proj
            copy_item["summary"] = _get_summary(item)
            enriched_list.append(copy_item)
            flat.append(copy_item)
        enriched_grouped[proj] = enriched_list

    flat.sort(key=lambda x: (x["order"], x["project"], x["filename"]))
    return ActionResult(
        ok=True,
        action_id="clerk.track",
        path=str(base),
        dry_run=dry_run,
        summary=f"{len(flat)} todo item(s) across {len(enriched_grouped)} project(s)",
        data={
            "total": len(flat),
            "grouped": enriched_grouped if group else None,
            "items": flat,
        },
    )


def _handle_agents_status(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    scope = str(params.get("scope", "all"))
    ws_dir = ctx.workspace_root
    report = agents_check_status(
        projects_dir=ws_dir,
        scope=scope,  # type: ignore[arg-type]
    )
    data = report.to_dict()
    return ActionResult(
        ok=report.is_healthy,
        action_id="clerk.agents_status",
        path=str(ws_dir or ctx.path),
        dry_run=dry_run,
        summary=f"Agent links: {data['summary']}",
        data=data,
    )


def _handle_agents_sync(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    scope = str(params.get("scope", "workspaces"))
    prune = bool(params.get("prune", False))
    ws_dir = ctx.workspace_root
    report = agents_sync_links(
        projects_dir=ws_dir,
        scope=scope,  # type: ignore[arg-type]
        dry_run=dry_run,
        prune=prune,
    )
    data = report.to_dict()
    return ActionResult(
        ok=True,
        action_id="clerk.agents_sync",
        path=str(ws_dir or ctx.path),
        dry_run=dry_run,
        summary=f"Agent sync ({'dry-run' if dry_run else 'applied'}): {data['summary']}",
        data=data,
    )


def _handle_fs_flatten(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    base = ctx.path if ctx.path.is_dir() else ctx.path.parent
    include_hidden = bool(params.get("include_hidden", False))
    max_depth = params.get("max_depth")
    limit = int(params.get("limit", 500))
    entries = flatten_tree(
        base,
        include_hidden=include_hidden,
        max_depth=int(max_depth) if max_depth is not None else None,
        limit=limit,
    )
    return ActionResult(
        ok=True,
        action_id="fs.flatten",
        path=str(base),
        dry_run=dry_run,
        summary=f"{len(entries)} flattened file(s) under {base.name}",
        data={"count": len(entries), "entries": [e.to_dict() for e in entries]},
    )


def _handle_fs_trash(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    raw_paths = params.get("paths") or [str(ctx.path)]
    res = trash_paths(raw_paths, dry_run=dry_run)
    return ActionResult(
        ok=res.ok,
        action_id="fs.trash",
        path=str(ctx.path),
        dry_run=dry_run,
        summary=f"Trashed {len(res.affected)} path(s)" if res.ok else "; ".join(res.errors),
        data=res.to_dict(),
        error="; ".join(res.errors) if res.errors else None,
    )


def register_builtin_actions(registry: ActionRegistry) -> None:
    """Register all built-in Clerk actions on ``registry``."""
    registry.register(
        ActionSpec(
            id="git.status_diff",
            title="Git Status & Diff Stat",
            description="Inspect git porcelain status, branch state, and diff summary.",
            category="git",
            group="git",
            scope="repo",
            prominence="secondary",
            mnemonic="s",
            key="G",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"git"}),
            safety="read",
            input_schema={
                "type": "object",
                "properties": {
                    "include_diff": {
                        "type": "boolean",
                        "description": "Include full unified git diff text (capped at 30 KB).",
                        "default": False,
                    }
                },
            },
            handler=_handle_git_status_diff,
        )
    )
    registry.register(
        ActionSpec(
            id="git.branches",
            title="List Git Branches",
            description="List local git branches, active branch, and configured upstreams.",
            category="git",
            group="git",
            scope="repo",
            prominence="secondary",
            mnemonic="b",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"git"}),
            safety="read",
            handler=_handle_git_branches,
        )
    )
    registry.register(
        ActionSpec(
            id="git.large_files",
            title="Check Large Files (>50 MiB Guard)",
            description="Scan repository working tree for oversized files before git commits.",
            category="git",
            group="git",
            scope="repo",
            prominence="primary",
            mnemonic="l",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"git"}),
            safety="read",
            input_schema={
                "type": "object",
                "properties": {
                    "max_mb": {
                        "type": "integer",
                        "description": "File size threshold in MiB (default 50).",
                        "default": 50,
                    }
                },
            },
            handler=_handle_git_large_files,
        )
    )
    registry.register(
        ActionSpec(
            id="curate.rollup_check",
            title="Rollup Readiness Audit",
            description="Verify branch, working tree, docs freshness, and version/CHANGELOG parity.",
            category="git",
            group="git",
            scope="repo",
            prominence="primary",
            mnemonic="r",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"git"}),
            safety="read",
            handler=_handle_curate_rollup_check,
        )
    )
    registry.register(
        ActionSpec(
            id="clerk.log",
            title="Create Journal Log Entry",
            description="Generate a timestamped YY.DDD-HHMMSS RST log entry under docsrc/log/.",
            category="docs",
            group="docs",
            scope="repo",
            prominence="primary",
            mnemonic="l",
            key="L",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"sphinx_docs"}),
            safety="write",
            input_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Log entry heading title."},
                    "excerpt": {"type": "string", "description": "Body or summary paragraph."},
                    "tags": {"type": "array", "description": "Optional list of tag strings."},
                    "category": {"type": "string", "description": "Optional category name."},
                    "author": {"type": "string", "description": "Author name."},
                },
                "required": ["title"],
            },
            handler=_handle_clerk_log,
        )
    )
    registry.register(
        ActionSpec(
            id="clerk.init",
            title="Scaffold New Project",
            description="Create a new Python 3.13 code, codex, or catalog repository.",
            category="code",
            group="code",
            scope="workspace",
            prominence="primary",
            mnemonic="n",
            levels=frozenset({"org", "workspace", "filesystem"}),
            safety="write",
            input_schema={
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "Repository slug."},
                    "archetype": {
                        "type": "string",
                        "enum": list(INIT_ARCHETYPES),
                        "default": "code",
                    },
                    "description": {"type": "string"},
                    "org": {"type": "string"},
                    "author": {"type": "string"},
                    "git_init": {"type": "boolean", "default": True},
                },
                "required": ["project_name"],
            },
            handler=_handle_clerk_init,
        )
    )
    registry.register(
        ActionSpec(
            id="clerk.track",
            title="Aggregate Project Todos",
            description="Scan docsrc/todos/ and org todos/ ordered by :order: frontmatter.",
            category="inspect",
            group="system",
            scope="workspace",
            prominence="secondary",
            mnemonic="t",
            key="T",
            levels=frozenset({"workspace", "org", "repo", "subtree"}),
            safety="read",
            input_schema={
                "type": "object",
                "properties": {
                    "group": {"type": "boolean", "default": True},
                },
            },
            handler=_handle_clerk_track,
        )
    )
    registry.register(
        ActionSpec(
            id="clerk.agents_status",
            title="Audit Agent Customization Symlinks",
            description="Verify canonical skills and agents symlinks across workspaces and global config.",
            category="agent",
            group="system",
            scope="workspace",
            prominence="secondary",
            mnemonic="a",
            levels=frozenset({"workspace", "org", "repo"}),
            safety="read",
            input_schema={
                "type": "object",
                "properties": {
                    "scope": {
                        "type": "string",
                        "enum": ["all", "workspaces", "global"],
                        "default": "all",
                    }
                },
            },
            handler=_handle_agents_status,
        )
    )
    registry.register(
        ActionSpec(
            id="clerk.agents_sync",
            title="Sync Agent Customization Symlinks",
            description="Synchronize canonical skills and agents symlinks into target directories.",
            category="agent",
            group="system",
            scope="workspace",
            prominence="secondary",
            mnemonic="s",
            levels=frozenset({"workspace", "org", "repo"}),
            safety="write",
            input_schema={
                "type": "object",
                "properties": {
                    "scope": {
                        "type": "string",
                        "enum": ["all", "workspaces", "global"],
                        "default": "workspaces",
                    },
                    "prune": {"type": "boolean", "default": False},
                },
            },
            handler=_handle_agents_sync,
        )
    )
    registry.register(
        ActionSpec(
            id="fs.flatten",
            title="Flatten Directory Tree",
            description="Recursively list files under the current directory (Ranger z_ parity).",
            category="fs",
            group="system",
            scope="file",
            prominence="palette_only",
            mnemonic="f",
            key="z",
            levels=frozenset({"filesystem", "repo", "subtree"}),
            safety="read",
            input_schema={
                "type": "object",
                "properties": {
                    "include_hidden": {"type": "boolean", "default": False},
                    "max_depth": {"type": "integer"},
                    "limit": {"type": "integer", "default": 500},
                },
            },
            handler=_handle_fs_flatten,
        )
    )
    registry.register(
        ActionSpec(
            id="fs.trash",
            title="Send to Trash (gio trash)",
            description="Safely move selected file(s) or current path to desktop trash.",
            category="fs",
            group="system",
            scope="file",
            danger=True,
            prominence="palette_only",
            mnemonic="x",
            key="x",
            levels=frozenset({"filesystem", "subtree", "file"}),
            safety="write",
            input_schema={
                "type": "object",
                "properties": {
                    "paths": {
                        "type": "array",
                        "description": "Paths to trash (defaults to current context path).",
                    }
                },
            },
            handler=_handle_fs_trash,
        )
    )
