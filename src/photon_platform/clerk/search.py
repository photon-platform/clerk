"""Fast fuzzy repository/file finder and ripgrep-powered content search for Clerk."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from .census import sweep_workspace
from .config import DEFAULT_IGNORE_DIRS, ClerkConfig, load_config
from .context import classify_file_kind

__all__ = [
    "fuzzy_score",
    "grep_content",
    "search_files_and_repos",
]


def fuzzy_score(query: str, text: str) -> int:
    """Return a positive fuzzy match score (higher is better), or ``0`` if no match."""
    q = query.strip().lower()
    if not q:
        return 1
    t = text.lower()
    if q == t:
        return 1000
    if t.startswith(q):
        return 800 - len(t)
    idx = t.find(q)
    if idx >= 0:
        # Bonus when matching right after a path separator or hyphen/underscore
        boundary = 120 if idx == 0 or t[idx - 1] in "/-_." else 0
        return 500 + boundary - idx - len(t) // 4

    # Subsequence match
    qi = 0
    score = 200
    consecutive = 0
    for ti, ch in enumerate(t):
        if ch == q[qi]:
            qi += 1
            consecutive += 1
            score += 12 * consecutive
            if ti == 0 or t[ti - 1] in "/-_.":
                score += 25
            if qi == len(q):
                return max(1, score - len(t) // 2)
        else:
            consecutive = 0
    return 0


def _collect_scope_files(scope: Path, *, max_files: int = 6000) -> list[str]:
    """List relative file paths under ``scope`` using ``rg --files`` with pure-Python fallback."""
    rg_bin = shutil.which("rg")
    if rg_bin:
        cmd = [rg_bin, "--files", "--no-messages", "--color=never"]
        for d in sorted(DEFAULT_IGNORE_DIRS):
            cmd.extend(["--glob", f"!{d}/**"])
        try:
            proc = subprocess.run(
                cmd,
                cwd=scope,
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            if proc.returncode in (0, 1):
                return [ln for ln in proc.stdout.splitlines() if ln][:max_files]
        except (OSError, subprocess.TimeoutExpired):
            pass

    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(scope):
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d not in DEFAULT_IGNORE_DIRS
        )
        dp = Path(dirpath)
        for fn in sorted(filenames):
            if fn.startswith("."):
                continue
            try:
                rel = (dp / fn).relative_to(scope).as_posix()
            except ValueError:
                continue
            out.append(rel)
            if len(out) >= max_files:
                return out
    return out


def search_files_and_repos(
    query: str,
    *,
    scope_path: Path | str | None = None,
    config: ClerkConfig | None = None,
    limit: int = 60,
) -> dict[str, Any]:
    """Fuzzy-search all workspace repositories and files within ``scope_path``."""
    t0 = time.perf_counter()
    cfg = config or load_config()
    q = query.strip()

    # 1. Workspace repositories from SQLite-cached census
    sweep = sweep_workspace(workspace_root=cfg.projects_dir, config=cfg)
    scored_repos: list[tuple[int, dict[str, Any]]] = []
    for snap in sweep.repos:
        slug = f"{snap.org}/{snap.name}"
        s_name = fuzzy_score(q, snap.name) * 2
        s_slug = fuzzy_score(q, slug)
        s_desc = fuzzy_score(q, snap.description) // 2 if snap.description else 0
        best = max(s_name, s_slug, s_desc)
        if best > 0:
            scored_repos.append(
                (
                    best,
                    {
                        "kind": "repo",
                        "org": snap.org,
                        "name": snap.name,
                        "slug": slug,
                        "path": snap.path,
                        "archetype": snap.archetype,
                        "branch": snap.branch,
                        "is_dirty": snap.is_dirty,
                        "description": snap.description,
                        "score": best,
                    },
                )
            )
    scored_repos.sort(key=lambda item: (-item[0], item[1]["slug"]))
    repo_limit = min(limit // 2 if scope_path else limit, 30)
    repos = [r for _, r in scored_repos[:repo_limit]]

    # 2. Files inside active scope (only when scoped below workspace root or when query is non-empty)
    files: list[dict[str, Any]] = []
    resolved_scope: Path | None = None
    if scope_path:
        cand = Path(scope_path).expanduser().resolve()
        if cand.is_file():
            cand = cand.parent
        if cand.is_dir() and cand != cfg.projects_dir.resolve():
            resolved_scope = cand

    if resolved_scope is not None:
        rel_files = _collect_scope_files(resolved_scope)
        scored_files: list[tuple[int, dict[str, Any]]] = []
        for rel in rel_files:
            fname = rel.rsplit("/", 1)[-1]
            best = max(fuzzy_score(q, fname) * 2, fuzzy_score(q, rel))
            if best > 0:
                full = resolved_scope / rel
                scored_files.append(
                    (
                        best,
                        {
                            "kind": "file",
                            "name": fname,
                            "rel_path": rel,
                            "path": str(full),
                            "file_kind": classify_file_kind(full),
                            "score": best,
                        },
                    )
                )
        scored_files.sort(key=lambda item: (-item[0], item[1]["rel_path"]))
        file_limit = max(10, limit - len(repos))
        files = [f for _, f in scored_files[:file_limit]]

    return {
        "query": q,
        "scope": str(resolved_scope) if resolved_scope else str(cfg.projects_dir),
        "repos": repos,
        "files": files,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def grep_content(
    query: str,
    *,
    scope_path: Path | str,
    glob: str | None = None,
    case_sensitive: bool = False,
    limit: int = 120,
) -> dict[str, Any]:
    """Search file contents under ``scope_path`` using ``rg --json`` (with pure-Python fallback)."""
    t0 = time.perf_counter()
    scope = Path(scope_path).expanduser().resolve()
    if scope.is_file():
        scope = scope.parent
    q = query.strip()
    if not q or not scope.is_dir():
        return {
            "query": q,
            "scope": str(scope),
            "backend": "none",
            "total": 0,
            "truncated": False,
            "matches": [],
            "elapsed_ms": 0.0,
        }

    rg_bin = shutil.which("rg")
    matches: list[dict[str, Any]] = []
    truncated = False

    if rg_bin:
        cmd = [
            rg_bin,
            "--json",
            "--fixed-strings",
            "--max-count",
            "10",
            "--max-filesize",
            "2M",
            "--no-messages",
        ]
        if not case_sensitive:
            cmd.append("--ignore-case")
        for d in sorted(DEFAULT_IGNORE_DIRS):
            cmd.extend(["--glob", f"!{d}/**"])
        if glob and glob.strip():
            for pat in glob.replace(",", " ").split():
                if pat.strip():
                    cmd.extend(["--glob", pat.strip()])
        cmd.extend(["--", q, "."])

        try:
            proc = subprocess.run(
                cmd,
                cwd=scope,
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            for raw_line in proc.stdout.splitlines():
                if not raw_line.startswith("{"):
                    continue
                try:
                    ev = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                if ev.get("type") != "match":
                    continue
                data = ev.get("data", {})
                rel_raw = data.get("path", {}).get("text", "")
                rel_clean = rel_raw.removeprefix("./")
                line_num = int(data.get("line_number") or 1)
                line_text = (data.get("lines", {}).get("text") or "").rstrip("\r\n")
                submatches = data.get("submatches") or []
                col = int(submatches[0].get("start", 0)) + 1 if submatches else 1
                full = (scope / rel_clean).resolve()
                matches.append(
                    {
                        "path": str(full),
                        "rel_path": rel_clean,
                        "name": full.name,
                        "line": line_num,
                        "col": col,
                        "text": line_text[:240],
                    }
                )
                if len(matches) >= limit:
                    truncated = True
                    break
            return {
                "query": q,
                "scope": str(scope),
                "backend": "rg",
                "total": len(matches),
                "truncated": truncated,
                "matches": matches,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            }
        except (OSError, subprocess.TimeoutExpired):
            pass

    # Pure-Python fallback
    flags = 0 if case_sensitive else re.IGNORECASE
    pattern = re.compile(re.escape(q), flags)
    glob_pats = [p.strip() for p in (glob or "").replace(",", " ").split() if p.strip()]
    for rel in _collect_scope_files(scope, max_files=2500):
        full = scope / rel
        if glob_pats and not any(full.match(p) for p in glob_pats):
            continue
        try:
            if full.stat().st_size > 1_048_576:
                continue
            raw = full.read_bytes()
            if b"\x00" in raw[:4096]:
                continue
            text = raw.decode("utf-8", errors="ignore")
        except OSError:
            continue
        file_hits = 0
        for idx, line in enumerate(text.splitlines(), start=1):
            m = pattern.search(line)
            if m:
                matches.append(
                    {
                        "path": str(full.resolve()),
                        "rel_path": rel,
                        "name": full.name,
                        "line": idx,
                        "col": m.start() + 1,
                        "text": line[:240],
                    }
                )
                file_hits += 1
                if len(matches) >= limit:
                    truncated = True
                    break
                if file_hits >= 10:
                    break
        if truncated:
            break

    return {
        "query": q,
        "scope": str(scope),
        "backend": "python",
        "total": len(matches),
        "truncated": truncated,
        "matches": matches,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }
