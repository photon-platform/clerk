"""Safe, structured Git workbench operations for PHOTON Clerk."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any, Literal

__all__ = [
    "find_git_root",
    "git_checkout",
    "git_commit",
    "git_commit_diff",
    "git_discard",
    "git_file_diff",
    "git_stage",
    "git_stash",
    "git_sync",
    "git_unstage",
    "git_workbench_status",
]

_COMMIT_HASH_RE = re.compile(r"^[0-9a-fA-F]{4,40}$")
_MAX_DIFF_CHARS = 180_000


def _run_git(
    repo_root: Path,
    args: list[str],
    *,
    timeout: int = 15,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def find_git_root(path: Path | str) -> Path | None:
    """Resolve the enclosing Git repository root for ``path``, or ``None``."""
    target = Path(path).expanduser().resolve()
    start = target if target.is_dir() else target.parent
    for cand in (start, *start.parents):
        if (cand / ".git").exists():
            return cand
    return None


def _has_head_commit(repo_root: Path) -> bool:
    proc = _run_git(repo_root, ["rev-parse", "--verify", "HEAD"])
    return proc.returncode == 0


def _validate_rel_path(repo_root: Path, rel_path: str) -> str:
    clean = rel_path.strip().lstrip("/")
    if not clean or clean.startswith("-"):
        raise ValueError(f"Invalid repository-relative path: {rel_path!r}")
    resolved = (repo_root / clean).resolve()
    root_res = repo_root.resolve()
    if resolved != root_res and not resolved.is_relative_to(root_res):
        raise ValueError(f"Path escapes repository root: {rel_path!r}")
    return clean


def _parse_porcelain_branch(header: str) -> dict[str, Any]:
    """Parse ``## branch...upstream [ahead N, behind M]``."""
    text = header.removeprefix("## ").strip()
    branch = text
    upstream = ""
    ahead = 0
    behind = 0

    if text.startswith("No commits yet on "):
        return {
            "branch": text.removeprefix("No commits yet on ").strip(),
            "upstream": "",
            "ahead": 0,
            "behind": 0,
            "unborn": True,
        }

    meta = ""
    if " [" in text and text.endswith("]"):
        main_part, meta_part = text.rsplit(" [", 1)
        meta = meta_part[:-1]
    else:
        main_part = text

    if "..." in main_part:
        branch, upstream = main_part.split("...", 1)
    else:
        branch = main_part

    if meta:
        m_a = re.search(r"ahead (\d+)", meta)
        m_b = re.search(r"behind (\d+)", meta)
        if m_a:
            ahead = int(m_a.group(1))
        if m_b:
            behind = int(m_b.group(1))

    return {
        "branch": branch.strip(),
        "upstream": upstream.strip(),
        "ahead": ahead,
        "behind": behind,
        "unborn": False,
    }


def git_workbench_status(path: Path | str, *, commit_limit: int = 30) -> dict[str, Any]:
    """Return structured working-tree status, branches, stashes, and recent commits."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}

    status_proc = _run_git(repo_root, ["status", "--porcelain=v1", "-b", "-uall"])
    if status_proc.returncode != 0:
        return {"ok": False, "error": status_proc.stderr.strip() or "git status failed"}

    lines = status_proc.stdout.splitlines()
    branch_info = (
        _parse_porcelain_branch(lines[0])
        if lines and lines[0].startswith("## ")
        else {"branch": "HEAD", "upstream": "", "ahead": 0, "behind": 0, "unborn": False}
    )

    files: list[dict[str, Any]] = []
    staged_count = 0
    unstaged_count = 0
    untracked_count = 0

    for raw in lines[1:]:
        if len(raw) < 4:
            continue
        x = raw[0]
        y = raw[1]
        rel = raw[3:]
        # Handle rename display "old -> new"
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1]
        # Unquote git-escaped paths if wrapped in quotes
        if len(rel) >= 2 and rel[0] == '"' and rel[-1] == '"':
            rel = rel[1:-1]

        untracked = x == "?" and y == "?"
        staged = not untracked and x not in (" ", "?")
        unstaged = not untracked and y not in (" ", "?")
        if untracked:
            untracked_count += 1
        if staged:
            staged_count += 1
        if unstaged:
            unstaged_count += 1

        files.append(
            {
                "path": rel,
                "abs_path": str((repo_root / rel).resolve()),
                "index_status": x,
                "worktree_status": y,
                "staged": staged,
                "unstaged": unstaged,
                "untracked": untracked,
                "status_code": f"{x}{y}",
            }
        )

    # Local branches
    br_proc = _run_git(
        repo_root,
        [
            "for-each-ref",
            "--sort=-committerdate",
            "--format=%(HEAD)\t%(refname:short)\t%(upstream:short)\t%(upstream:trackshort)",
            "refs/heads",
        ],
    )
    branches: list[dict[str, Any]] = []
    if br_proc.returncode == 0:
        for bline in br_proc.stdout.splitlines():
            parts = bline.split("\t")
            if len(parts) >= 2:
                branches.append(
                    {
                        "current": parts[0].strip() == "*",
                        "name": parts[1].strip(),
                        "upstream": parts[2].strip() if len(parts) > 2 else "",
                        "track": parts[3].strip() if len(parts) > 3 else "",
                    }
                )

    # Stashes
    st_proc = _run_git(repo_root, ["stash", "list", "--format=%gd\t%s"])
    stashes: list[dict[str, str]] = []
    if st_proc.returncode == 0:
        for sline in st_proc.stdout.splitlines():
            if "\t" in sline:
                ref, msg = sline.split("\t", 1)
                stashes.append({"ref": ref.strip(), "message": msg.strip()})

    # Recent commits (tolerates unborn branch)
    commits: list[dict[str, str]] = []
    log_proc = _run_git(
        repo_root,
        [
            "log",
            f"-n{max(1, min(commit_limit, 100))}",
            "--format=%H\t%h\t%cs\t%an\t%s",
        ],
    )
    if log_proc.returncode == 0:
        for cline in log_proc.stdout.splitlines():
            parts = cline.split("\t", 4)
            if len(parts) == 5:
                commits.append(
                    {
                        "hash": parts[0],
                        "short": parts[1],
                        "date": parts[2],
                        "author": parts[3],
                        "subject": parts[4],
                    }
                )

    return {
        "ok": True,
        "repo_root": str(repo_root),
        "repo_name": repo_root.name,
        "branch": branch_info["branch"],
        "upstream": branch_info["upstream"],
        "ahead": branch_info["ahead"],
        "behind": branch_info["behind"],
        "unborn": branch_info["unborn"],
        "is_dirty": bool(files),
        "staged_count": staged_count,
        "unstaged_count": unstaged_count,
        "untracked_count": untracked_count,
        "files": files,
        "branches": branches,
        "stashes": stashes,
        "commits": commits,
    }


def git_file_diff(
    path: Path | str,
    rel_path: str,
    *,
    staged: bool = False,
) -> dict[str, Any]:
    """Return unified diff (or new-file preview for untracked files) for ``rel_path``."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}
    try:
        clean = _validate_rel_path(repo_root, rel_path)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    args = ["diff", "--no-color", "--cached", "--", clean] if staged else ["diff", "--no-color", "--", clean]
    proc = _run_git(repo_root, args)
    diff_text = proc.stdout

    # Fallback: show newly added/untracked file contents as synthetic additions
    if not diff_text.strip() and not staged:
        full = repo_root / clean
        if full.is_file():
            try:
                raw = full.read_bytes()
                if b"\x00" in raw[:4096]:
                    diff_text = f"Binary untracked file: {clean} ({len(raw):,} bytes)\n"
                else:
                    text = raw[:65_536].decode("utf-8", errors="replace")
                    body_lines = text.splitlines()
                    header = f"--- /dev/null\n+++ b/{clean}\n@@ -0,0 +1,{len(body_lines)} @@\n"
                    diff_text = header + "\n".join(f"+{ln}" for ln in body_lines)
                    if len(raw) > 65_536:
                        diff_text += "\n... (truncated at 64 KiB)"
            except OSError as exc:
                diff_text = f"Unable to read file: {exc}"

    truncated = False
    if len(diff_text) > _MAX_DIFF_CHARS:
        diff_text = diff_text[:_MAX_DIFF_CHARS] + "\n... (diff truncated)"
        truncated = True

    return {
        "ok": True,
        "kind": "file",
        "repo_root": str(repo_root),
        "rel_path": clean,
        "abs_path": str((repo_root / clean).resolve()),
        "staged": staged,
        "truncated": truncated,
        "diff": diff_text,
    }


def git_commit_diff(path: Path | str, commit_hash: str) -> dict[str, Any]:
    """Return commit metadata, stat summary, and unified patch for ``commit_hash``."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}
    token = commit_hash.strip()
    if not _COMMIT_HASH_RE.match(token):
        return {"ok": False, "error": f"Invalid commit hash: {commit_hash!r}"}

    proc = _run_git(repo_root, ["show", "--no-color", "--stat", "--patch", token])
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.strip() or f"git show failed for {token}"}

    diff_text = proc.stdout
    truncated = False
    if len(diff_text) > _MAX_DIFF_CHARS:
        diff_text = diff_text[:_MAX_DIFF_CHARS] + "\n... (commit patch truncated)"
        truncated = True

    return {
        "ok": True,
        "kind": "commit",
        "repo_root": str(repo_root),
        "commit": token,
        "truncated": truncated,
        "diff": diff_text,
    }


def git_stage(
    path: Path | str,
    *,
    paths: list[str] | None = None,
    all_files: bool = False,
) -> dict[str, Any]:
    """Stage specific relative paths or all working-tree changes."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}

    if all_files:
        proc = _run_git(repo_root, ["add", "-A"])
    else:
        if not paths:
            return {"ok": False, "error": "Provide paths or set all_files=True."}
        try:
            clean = [_validate_rel_path(repo_root, p) for p in paths]
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        proc = _run_git(repo_root, ["add", "--", *clean])

    return {
        "ok": proc.returncode == 0,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "summary": "Staged all changes" if all_files else f"Staged {len(paths or [])} file(s)",
    }


def git_unstage(
    path: Path | str,
    *,
    paths: list[str] | None = None,
    all_files: bool = False,
) -> dict[str, Any]:
    """Unstage specific relative paths or all staged changes."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}

    has_head = _has_head_commit(repo_root)
    if all_files:
        args = ["reset", "HEAD"] if has_head else ["rm", "-r", "--cached", "."]
        proc = _run_git(repo_root, args)
    else:
        if not paths:
            return {"ok": False, "error": "Provide paths or set all_files=True."}
        try:
            clean = [_validate_rel_path(repo_root, p) for p in paths]
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        args = ["reset", "HEAD", "--", *clean] if has_head else ["rm", "--cached", "--", *clean]
        proc = _run_git(repo_root, args)

    return {
        "ok": proc.returncode == 0,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "summary": "Unstaged all changes" if all_files else f"Unstaged {len(paths or [])} file(s)",
    }


def git_discard(
    path: Path | str,
    rel_path: str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Discard unstaged working-tree edits on a tracked file (never deletes untracked files)."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}
    try:
        clean = _validate_rel_path(repo_root, rel_path)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    tracked = _run_git(repo_root, ["ls-files", "--error-unmatch", "--", clean]).returncode == 0
    if not tracked:
        return {
            "ok": False,
            "error": f"{clean} is untracked; remove it via Files trash (dD) instead.",
        }
    if dry_run:
        return {"ok": True, "dry_run": True, "summary": f"Would discard edits in {clean}"}

    proc = _run_git(repo_root, ["checkout", "--", clean])
    return {
        "ok": proc.returncode == 0,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "summary": f"Discarded working changes in {clean}",
    }


def git_commit(
    path: Path | str,
    message: str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create a commit from currently staged changes."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}
    msg = message.strip()
    if not msg:
        return {"ok": False, "error": "Commit message cannot be empty."}

    staged_check = _run_git(repo_root, ["diff", "--cached", "--name-only"])
    staged_files = [ln for ln in staged_check.stdout.splitlines() if ln.strip()]
    if not staged_files:
        return {"ok": False, "error": "No staged changes to commit. Stage files first."}

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "staged_files": staged_files,
            "summary": f"Would commit {len(staged_files)} staged file(s): {msg.splitlines()[0]}",
        }

    proc = _run_git(repo_root, ["commit", "-m", msg])
    return {
        "ok": proc.returncode == 0,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "summary": (proc.stdout.splitlines()[0] if proc.stdout.splitlines() else f"Committed: {msg.splitlines()[0]}")
        if proc.returncode == 0
        else (proc.stderr.strip() or "git commit failed"),
    }


def git_checkout(
    path: Path | str,
    branch: str,
    *,
    create: bool = False,
) -> dict[str, Any]:
    """Switch to an existing branch or create a new branch."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}
    br = branch.strip()
    if not br or br.startswith("-"):
        return {"ok": False, "error": f"Invalid branch name: {branch!r}"}
    valid = _run_git(repo_root, ["check-ref-format", "--branch", br])
    if valid.returncode != 0:
        return {"ok": False, "error": f"Invalid git branch name: {br!r}"}

    args = ["checkout", "-b", br] if create else ["checkout", br]
    proc = _run_git(repo_root, args)
    return {
        "ok": proc.returncode == 0,
        "branch": br,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "summary": f"Created & switched to {br}" if create else f"Switched to {br}",
    }


def git_stash(
    path: Path | str,
    *,
    action: Literal["push", "pop"] = "push",
    message: str = "",
) -> dict[str, Any]:
    """Push working-tree changes onto the stash stack or pop the latest stash."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}

    if action == "push":
        args = ["stash", "push", "-u"]
        if message.strip():
            args.extend(["-m", message.strip()])
    else:
        args = ["stash", "pop"]

    proc = _run_git(repo_root, args)
    out = proc.stdout.strip()
    err = proc.stderr.strip()
    return {
        "ok": proc.returncode == 0,
        "stdout": out,
        "stderr": err,
        "summary": out.splitlines()[0] if out else (err.splitlines()[0] if err else f"git stash {action}"),
    }


def git_sync(
    path: Path | str,
    *,
    action: Literal["pull", "push", "fetch"] = "pull",
) -> dict[str, Any]:
    """Run ``git fetch``, ``git pull --ff-only``, or ``git push``."""
    repo_root = find_git_root(path)
    if repo_root is None:
        return {"ok": False, "error": "Path is not inside a git repository."}

    cmd_map = {
        "fetch": ["fetch", "--prune"],
        "pull": ["pull", "--ff-only"],
        "push": ["push"],
    }
    try:
        proc = _run_git(repo_root, cmd_map[action], timeout=30)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"git {action} timed out after 30s"}

    out = proc.stdout.strip()
    err = proc.stderr.strip()
    return {
        "ok": proc.returncode == 0,
        "stdout": out,
        "stderr": err,
        "summary": (out or err or f"git {action} completed").splitlines()[0],
    }
