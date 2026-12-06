"""Fast SQLite mtime-cached situational awareness census across all PHOTON/GEOMETOR orgs."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import time
import tomllib
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .config import ClerkConfig, load_config
from .context import (
    _has_non_git_project_markers,
    _peek_rst_meta,
    detect_archetype_and_capabilities,
    determine_context,
    route_processes,
)

__all__ = [
    "CENSUS_SCHEMA_VERSION",
    "CensusStore",
    "OrgSummary",
    "RepoSnapshot",
    "WorkspaceSweepResult",
    "discover_org_repos",
    "discover_orgs",
    "inspect_node",
    "scan_repo",
    "sweep_workspace",
]

CENSUS_SCHEMA_VERSION = 1

_SKIP_ORG_DIRS = frozenset(
    {
        "todos",
        "dist",
        ".git",
        ".venv",
        ".agents",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
    }
)

_SKIP_REPO_INFRA = frozenset(
    {
        ".agents",
        ".venv",
        "venv",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "__pycache__",
        "dist",
        "build",
        "todos",
        "pypi_test_env",
        "uv_test_env",
        "_demos",
        "_refs",
    }
)

_FOLIO_PNG_RE = re.compile(r"^\d{3,4}\.png$", re.IGNORECASE)
_FOLIO_RST_RE = re.compile(r"^\d{3,4}\.rst$", re.IGNORECASE)
_LOG_STAMP_RE = re.compile(r"^\d{2}\.\d{3}-\d{6}$")


@dataclass(frozen=True)
class RepoSnapshot:
    """Empirical git, documentation, codex, studio, and process snapshot for one repo."""

    org: str
    name: str
    path: str
    archetype: str
    capabilities: tuple[str, ...] = ()
    version: str = ""
    description: str = ""
    medallion_path: str | None = None
    has_git: bool = False
    branch: str | None = None
    is_dirty: bool = False
    dirty_count: int = 0
    staged_count: int = 0
    unstaged_count: int = 0
    untracked_count: int = 0
    ahead: int = 0
    behind: int = 0
    stash_count: int = 0
    latest_tag: str | None = None
    last_commit_ts: int = 0
    last_commit_subject: str = ""
    has_docsrc: bool = False
    has_docs: bool = False
    docs_status: str = "none"
    docsrc_rst_count: int = 0
    py_file_count: int = 0
    test_file_count: int = 0
    todo_count: int = 0
    latest_log_date: str | None = None
    pdf_count: int = 0
    folio_png_count: int = 0
    folio_rst_count: int = 0
    svg_count: int = 0
    has_apparatus: bool = False
    folio_review_stats: dict[str, int] = field(default_factory=dict)
    book_subtrees: tuple[dict[str, str], ...] = ()
    video_package_count: int = 0
    youtube_published_count: int = 0
    press_series: str | None = None
    press_stage: str | None = None
    health_flags: tuple[str, ...] = ()
    governing_skills: tuple[str, ...] = ()
    companion_mcp_servers: tuple[str, ...] = ()

    @property
    def needs_attention(self) -> bool:
        """Return whether this repo has any actionable health flag."""
        return bool(self.health_flags)

    def to_dict(self) -> dict[str, Any]:
        """Serialize snapshot to a JSON-friendly dictionary."""
        data = asdict(self)
        data["capabilities"] = list(self.capabilities)
        data["book_subtrees"] = list(self.book_subtrees)
        data["health_flags"] = list(self.health_flags)
        data["governing_skills"] = list(self.governing_skills)
        data["companion_mcp_servers"] = list(self.companion_mcp_servers)
        data["needs_attention"] = self.needs_attention
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RepoSnapshot:
        """Reconstruct a :class:`RepoSnapshot` from cached JSON data."""
        return cls(
            org=str(data.get("org", "")),
            name=str(data.get("name", "")),
            path=str(data.get("path", "")),
            archetype=str(data.get("archetype", "generic")),
            capabilities=tuple(data.get("capabilities") or ()),
            version=str(data.get("version", "")),
            description=str(data.get("description", "")),
            medallion_path=data.get("medallion_path"),
            has_git=bool(data.get("has_git", False)),
            branch=data.get("branch"),
            is_dirty=bool(data.get("is_dirty", False)),
            dirty_count=int(data.get("dirty_count", 0)),
            staged_count=int(data.get("staged_count", 0)),
            unstaged_count=int(data.get("unstaged_count", 0)),
            untracked_count=int(data.get("untracked_count", 0)),
            ahead=int(data.get("ahead", 0)),
            behind=int(data.get("behind", 0)),
            stash_count=int(data.get("stash_count", 0)),
            latest_tag=data.get("latest_tag"),
            last_commit_ts=int(data.get("last_commit_ts", 0)),
            last_commit_subject=str(data.get("last_commit_subject", "")),
            has_docsrc=bool(data.get("has_docsrc", False)),
            has_docs=bool(data.get("has_docs", False)),
            docs_status=str(data.get("docs_status", "none")),
            docsrc_rst_count=int(data.get("docsrc_rst_count", 0)),
            py_file_count=int(data.get("py_file_count", 0)),
            test_file_count=int(data.get("test_file_count", 0)),
            todo_count=int(data.get("todo_count", 0)),
            latest_log_date=data.get("latest_log_date"),
            pdf_count=int(data.get("pdf_count", 0)),
            folio_png_count=int(data.get("folio_png_count", 0)),
            folio_rst_count=int(data.get("folio_rst_count", 0)),
            svg_count=int(data.get("svg_count", 0)),
            has_apparatus=bool(data.get("has_apparatus", False)),
            folio_review_stats=dict(data.get("folio_review_stats") or {}),
            book_subtrees=tuple(data.get("book_subtrees") or ()),
            video_package_count=int(data.get("video_package_count", 0)),
            youtube_published_count=int(data.get("youtube_published_count", 0)),
            press_series=data.get("press_series"),
            press_stage=data.get("press_stage"),
            health_flags=tuple(data.get("health_flags") or ()),
            governing_skills=tuple(data.get("governing_skills") or ()),
            companion_mcp_servers=tuple(data.get("companion_mcp_servers") or ()),
        )


@dataclass(frozen=True)
class OrgSummary:
    """Aggregated situational-awareness rollup for one organization directory."""

    org: str
    path: str
    repo_count: int
    git_repo_count: int
    dirty_count: int
    non_main_count: int
    ahead_count: int
    missing_docs_count: int
    stale_docs_count: int
    todo_count: int
    org_todo_count: int
    archetype_counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        """Serialize summary to a JSON-friendly dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class WorkspaceSweepResult:
    """Result of sweeping an organization or the entire workspace."""

    workspace_root: str
    org_filter: str | None
    elapsed_ms: float
    cache_hits: int
    cache_misses: int
    total_repos: int
    matched_repos: int
    dirty_count: int
    non_main_count: int
    ahead_count: int
    missing_docs_count: int
    stale_docs_count: int
    total_todos: int
    archetype_counts: dict[str, int]
    orgs: tuple[OrgSummary, ...]
    repos: tuple[RepoSnapshot, ...]

    def to_dict(self) -> dict[str, Any]:
        """Serialize sweep result to a JSON-friendly dictionary."""
        return {
            "workspace_root": self.workspace_root,
            "org_filter": self.org_filter,
            "elapsed_ms": round(self.elapsed_ms, 2),
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "total_repos": self.total_repos,
            "matched_repos": self.matched_repos,
            "dirty_count": self.dirty_count,
            "non_main_count": self.non_main_count,
            "ahead_count": self.ahead_count,
            "missing_docs_count": self.missing_docs_count,
            "stale_docs_count": self.stale_docs_count,
            "total_todos": self.total_todos,
            "archetype_counts": dict(self.archetype_counts),
            "orgs": [o.to_dict() for o in self.orgs],
            "repos": [r.to_dict() for r in self.repos],
        }


def _stat_token(path: Path) -> str:
    """Return a compact mtime/size token for a single path if it exists."""
    try:
        st = path.stat()
        return f"{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return "-"


def _compute_repo_fingerprint(repo_dir: Path, shelf_mtime: str = "") -> str:
    """Compute a fast stat-only fingerprint to decide whether SQLite cache is fresh."""
    git_dir = repo_dir / ".git"
    head_ref_token = "-"
    if git_dir.is_dir():
        head_file = git_dir / "HEAD"
        try:
            head_txt = head_file.read_text(encoding="utf-8", errors="ignore").strip()
            if head_txt.startswith("ref: "):
                ref_path = git_dir / head_txt[5:].strip()
                head_ref_token = _stat_token(ref_path)
            else:
                head_ref_token = head_txt[:16]
        except OSError:
            pass

    probes = (
        _stat_token(repo_dir),
        _stat_token(git_dir / "HEAD"),
        _stat_token(git_dir / "index"),
        _stat_token(git_dir / "packed-refs"),
        _stat_token(git_dir / "logs" / "refs" / "stash"),
        head_ref_token,
        _stat_token(repo_dir / "pyproject.toml"),
        _stat_token(repo_dir / "CHANGELOG.rst"),
        _stat_token(repo_dir / "docs" / "index.html"),
        _stat_token(repo_dir / "docsrc"),
        _stat_token(repo_dir / "docsrc" / "conf.py"),
        _stat_token(repo_dir / "docsrc" / "index.rst"),
        _stat_token(repo_dir / "docsrc" / "log"),
        _stat_token(repo_dir / "docsrc" / "todos"),
        _stat_token(repo_dir / "todos"),
        _stat_token(repo_dir / "resources"),
        _stat_token(repo_dir / "videos" / "STUDIO.md"),
        _stat_token(repo_dir / "episodes" / "STUDIO.md"),
        shelf_mtime,
    )
    raw = "|".join(probes).encode("utf-8")
    return hashlib.blake2b(raw, digest_size=12).hexdigest()


def _load_press_shelf(workspace_root: Path) -> tuple[dict[str, dict[str, str]], str]:
    """Load optional ``geometor/press/resources/shelf.yaml`` series & stage metadata."""
    shelf_path = workspace_root / "geometor" / "press" / "resources" / "shelf.yaml"
    if not shelf_path.is_file():
        return {}, ""
    token = _stat_token(shelf_path)
    try:
        data = yaml.safe_load(shelf_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}, token

    mapping: dict[str, dict[str, str]] = {}
    if isinstance(data, dict):
        repos_list = (
            data.get("catalog")
            or data.get("repos")
            or data.get("repositories")
            or data.get("entries")
        )
        if isinstance(repos_list, list):
            for item in repos_list:
                if not isinstance(item, dict):
                    continue
                rname = item.get("repo") or item.get("name") or item.get("id")
                if isinstance(rname, str):
                    mapping[rname] = {
                        "series": str(item.get("series") or item.get("spine") or ""),
                        "stage": str(item.get("stage") or item.get("readiness") or ""),
                    }
        elif isinstance(repos_list, dict):
            for rname, item in repos_list.items():
                if isinstance(item, dict):
                    mapping[str(rname)] = {
                        "series": str(item.get("series") or item.get("spine") or ""),
                        "stage": str(item.get("stage") or item.get("readiness") or ""),
                    }
    return mapping, token


def _run_git(repo_dir: Path, args: list[str]) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", *args],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _scan_git_telemetry(repo_dir: Path) -> dict[str, Any]:
    """Gather branch, porcelain counts, ahead/behind, stashes, tag, and last commit."""
    result: dict[str, Any] = {
        "has_git": (repo_dir / ".git").exists(),
        "branch": None,
        "is_dirty": False,
        "dirty_count": 0,
        "staged_count": 0,
        "unstaged_count": 0,
        "untracked_count": 0,
        "ahead": 0,
        "behind": 0,
        "stash_count": 0,
        "latest_tag": None,
        "last_commit_ts": 0,
        "last_commit_subject": "",
    }
    if not result["has_git"]:
        return result

    porcelain = _run_git(repo_dir, ["status", "--porcelain=v1", "--branch"])
    if porcelain is not None:
        lines = porcelain.splitlines()
        if lines and lines[0].startswith("## "):
            hdr = lines[0][3:]
            branch_part = hdr.split("...", 1)[0].strip()
            if branch_part.startswith("No commits yet on "):
                branch_part = branch_part.removeprefix("No commits yet on ").strip()
            result["branch"] = branch_part
            ahead_m = re.search(r"ahead (\d+)", hdr)
            behind_m = re.search(r"behind (\d+)", hdr)
            if ahead_m:
                result["ahead"] = int(ahead_m.group(1))
            if behind_m:
                result["behind"] = int(behind_m.group(1))
            lines = lines[1:]

        staged = 0
        unstaged = 0
        untracked = 0
        for line in lines:
            if len(line) < 2:
                continue
            x, y = line[0], line[1]
            if x == "?" and y == "?":
                untracked += 1
            else:
                if x not in {" ", "?"}:
                    staged += 1
                if y not in {" ", "?"}:
                    unstaged += 1
        dirty_total = len(lines)
        result["dirty_count"] = dirty_total
        result["staged_count"] = staged
        result["unstaged_count"] = unstaged
        result["untracked_count"] = untracked
        result["is_dirty"] = dirty_total > 0

    stash_out = _run_git(repo_dir, ["stash", "list"])
    if stash_out:
        result["stash_count"] = len(stash_out.splitlines())

    tag_out = _run_git(repo_dir, ["tag", "--sort=-version:refname"])
    if tag_out:
        first_tag = tag_out.splitlines()[0].strip()
        if first_tag:
            result["latest_tag"] = first_tag

    log_out = _run_git(repo_dir, ["log", "-1", "--format=%ct%x1f%s"])
    if log_out and "\x1f" in log_out:
        ts_str, subj = log_out.strip().split("\x1f", 1)
        if ts_str.isdigit():
            result["last_commit_ts"] = int(ts_str)
        result["last_commit_subject"] = subj.strip()[:120]

    return result


def _extract_version_and_desc(repo_dir: Path) -> tuple[str, str]:
    """Read static/dynamic package version and description from ``pyproject.toml`` or ``__init__.py``."""
    version = ""
    desc = ""
    pyproject = repo_dir / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            proj = data.get("project", {})
            if isinstance(proj, dict):
                version = str(proj.get("version", ""))
                desc = str(proj.get("description", ""))
        except (OSError, tomllib.TOMLDecodeError):
            pass

    if not version and (repo_dir / "src").is_dir():
        for init_py in (repo_dir / "src").rglob("__init__.py"):
            try:
                txt = init_py.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', txt, re.MULTILINE)
            if match:
                version = match.group(1)
                break
    return version, desc


def _count_todos(repo_dir: Path) -> int:
    """Count non-index todo files under ``docsrc/todos/`` and ``todos/``."""
    total = 0
    for candidate in (repo_dir / "docsrc" / "todos", repo_dir / "todos"):
        if not candidate.is_dir():
            continue
        try:
            for entry in candidate.rglob("*"):
                if (
                    entry.is_file()
                    and entry.suffix.lower() in {".rst", ".md"}
                    and entry.name.lower() not in {"index.rst", "index.md"}
                ):
                    total += 1
        except OSError:
            pass
    if (repo_dir / "docsrc" / "todos.rst").is_file():
        total += 1
    return total


def _latest_log_date(repo_dir: Path) -> str | None:
    """Return the latest journal-day stamp under ``docsrc/log/`` or ``docsrc/logs/``."""
    stamps: list[str] = []
    for log_dir in (repo_dir / "docsrc" / "log", repo_dir / "docsrc" / "logs"):
        if not log_dir.is_dir():
            continue
        try:
            for entry in log_dir.iterdir():
                if entry.is_dir() and _LOG_STAMP_RE.match(entry.name):
                    stamps.append(entry.name)
        except OSError:
            pass
    return max(stamps) if stamps else None


def _scan_docs(repo_dir: Path) -> tuple[bool, bool, str, int, int, tuple[dict[str, str], ...]]:
    """Inspect ``docsrc/`` and ``docs/`` for freshness, counts, and Book Codex subtrees."""
    docsrc = repo_dir / "docsrc"
    has_docsrc = docsrc.is_dir()
    docs_dir = repo_dir / "docs"
    docs_index = docs_dir / "index.html"
    has_docs = docs_index.is_file()
    if not has_docsrc:
        return False, has_docs, "none", 0, 0, ()

    built_mtime = 0.0
    if has_docs:
        try:
            built_mtime = docs_index.stat().st_mtime
        except OSError:
            has_docs = False
    if has_docs:
        for marker in (".buildinfo", "objects.inv", "searchindex.js"):
            try:
                mp = docs_dir / marker
                if mp.is_file():
                    built_mtime = max(built_mtime, mp.stat().st_mtime)
            except OSError:
                pass

    rst_count = 0
    svg_count = 0
    newest_src_mtime = 0.0
    stack: list[Path] = [docsrc]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    name = entry.name
                    if name in {".archive", "_build", ".doctrees", "__pycache__"}:
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if name == "api" and cur.name == "modules":
                                continue
                            stack.append(Path(entry.path))
                            continue
                    except OSError:
                        continue
                    lower = name.lower()
                    if lower.endswith(".rst"):
                        rst_count += 1
                        try:
                            mt = entry.stat(follow_symlinks=False).st_mtime
                            newest_src_mtime = max(newest_src_mtime, mt)
                        except OSError:
                            pass
                    elif lower == "conf.py":
                        try:
                            mt = entry.stat(follow_symlinks=False).st_mtime
                            newest_src_mtime = max(newest_src_mtime, mt)
                        except OSError:
                            pass
                    elif lower.endswith(".svg"):
                        svg_count += 1
        except OSError:
            continue

    if not has_docs:
        docs_status = "missing"
    elif newest_src_mtime > built_mtime + 1.0:
        docs_status = "stale"
    else:
        docs_status = "fresh"

    book_subtrees: list[dict[str, str]] = []
    try:
        for sub in sorted(docsrc.iterdir()):
            idx = sub / "index.rst"
            if sub.is_dir() and not sub.name.startswith((".", "_")) and idx.is_file():
                meta = _peek_rst_meta(idx)
                if meta.get("layout") == "book" or "book_title" in meta:
                    book_subtrees.append(
                        {
                            "slug": sub.name,
                            "title": meta.get("book_title") or meta.get("title") or sub.name,
                            "author": meta.get("author", ""),
                            "year": meta.get("year", ""),
                        }
                    )
        if not book_subtrees and (docsrc / "index.rst").is_file():
            meta = _peek_rst_meta(docsrc / "index.rst")
            if meta.get("layout") == "book" or "book_title" in meta:
                book_subtrees.append(
                    {
                        "slug": ".",
                        "title": meta.get("book_title") or meta.get("title") or repo_dir.name,
                        "author": meta.get("author", ""),
                        "year": meta.get("year", ""),
                    }
                )
    except OSError:
        pass

    return has_docsrc, has_docs, docs_status, rst_count, svg_count, tuple(book_subtrees)


def _scan_resources(repo_dir: Path) -> tuple[int, int, int, int, bool, dict[str, int]]:
    """Inspect ``resources/`` for PDFs, folio PNGs/RSTs, SVGs, apparatus, and folio reviews."""
    res_dir = repo_dir / "resources"
    if not res_dir.is_dir():
        return 0, 0, 0, 0, False, {}

    pdfs = 0
    folio_pngs = 0
    folio_rsts = 0
    res_svgs = 0
    has_apparatus = False
    review_stats: dict[str, int] = {}

    stack: list[Path] = [res_dir]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    name = entry.name
                    if name.startswith(".") or name in {"__pycache__", "node_modules"}:
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                            continue
                    except OSError:
                        continue
                    lower = name.lower()
                    if lower.endswith(".pdf"):
                        pdfs += 1
                    elif lower.endswith(".png") and _FOLIO_PNG_RE.match(name):
                        folio_pngs += 1
                    elif lower.endswith(".rst") and _FOLIO_RST_RE.match(name):
                        folio_rsts += 1
                    elif lower.endswith(".svg"):
                        res_svgs += 1
                    elif lower in {"persons.json", "citations.json", "glossary.json"}:
                        has_apparatus = True
                    elif lower == "folio_reviews.json":
                        try:
                            rev_data = json.loads(Path(entry.path).read_text(encoding="utf-8"))
                            reviews = (
                                rev_data.get("reviews", rev_data)
                                if isinstance(rev_data, dict)
                                else {}
                            )
                            if isinstance(reviews, dict):
                                for rec in reviews.values():
                                    status = (
                                        rec.get("status", "unreviewed")
                                        if isinstance(rec, dict)
                                        else str(rec)
                                    )
                                    review_stats[status] = review_stats.get(status, 0) + 1
                        except (OSError, json.JSONDecodeError):
                            pass
        except OSError:
            continue

    return pdfs, folio_pngs, folio_rsts, res_svgs, has_apparatus, review_stats


def _scan_studio(repo_dir: Path) -> tuple[int, int]:
    """Count video production packages and published YouTube broadcasts."""
    packages = 0
    published = 0
    for base_name in ("videos", "episodes"):
        base = repo_dir / base_name
        if not base.is_dir():
            continue
        try:
            for sub in base.iterdir():
                if not sub.is_dir() or sub.name.startswith("."):
                    continue
                if (sub / "script.scr").is_file() or (sub / "youtube.json").is_file():
                    packages += 1
                yt = sub / "youtube.json"
                if yt.is_file():
                    try:
                        yt_data = json.loads(yt.read_text(encoding="utf-8"))
                        if isinstance(yt_data, dict) and (
                            yt_data.get("long_id") or yt_data.get("short_id") or yt_data.get("id")
                        ):
                            published += 1
                    except (OSError, json.JSONDecodeError):
                        pass
        except OSError:
            pass
    return packages, published


def scan_repo(
    repo_dir: Path,
    *,
    org_name: str | None = None,
    shelf_entry: dict[str, str] | None = None,
) -> RepoSnapshot:
    """Perform a full read-only telemetry scan of a single repository directory.

    Args:
        repo_dir: Repository root directory.
        org_name: Parent organization name (defaults to ``repo_dir.parent.name``).
        shelf_entry: Optional Press ``shelf.yaml`` enrichment dict.

    Returns:
        Populated :class:`RepoSnapshot`.
    """
    resolved = repo_dir.resolve()
    org = org_name or resolved.parent.name
    archetype, caps = detect_archetype_and_capabilities(resolved, org_name=org)
    git_info = _scan_git_telemetry(resolved)
    version, desc = _extract_version_and_desc(resolved)
    has_docsrc, has_docs, docs_status, rst_count, docsrc_svgs, book_subtrees = _scan_docs(resolved)
    pdfs, folio_pngs, folio_rsts, res_svgs, has_apparatus, review_stats = _scan_resources(resolved)
    vid_pkgs, yt_pub = _scan_studio(resolved)

    src_dir = resolved / "src"
    py_files = sum(1 for _ in src_dir.rglob("*.py")) if src_dir.is_dir() else 0
    tests_dir = resolved / "tests"
    test_files = sum(1 for _ in tests_dir.rglob("test_*.py")) if tests_dir.is_dir() else 0
    todo_count = _count_todos(resolved)
    latest_log = _latest_log_date(resolved)

    medallion = resolved / "docsrc" / "_static" / "medallion.svg"
    medallion_path = str(medallion) if medallion.is_file() else None

    press_series = (shelf_entry or {}).get("series") or None
    press_stage = (shelf_entry or {}).get("stage") or None
    if press_series or press_stage:
        caps = caps | frozenset({"press_shelf"})

    flags: list[str] = []
    if git_info["is_dirty"]:
        flags.append(f"dirty:{git_info['dirty_count']}")
    branch = git_info["branch"]
    if branch and branch not in {"main", "master", "HEAD"}:
        flags.append(f"branch:{branch}")
    if git_info["ahead"] > 0:
        flags.append(f"ahead:{git_info['ahead']}")
    if git_info["behind"] > 0:
        flags.append(f"behind:{git_info['behind']}")
    if docs_status == "missing" and "sphinx_docs" in caps:
        flags.append("docs_missing")
    elif docs_status == "stale":
        flags.append("docs_stale")
    needs_fix = review_stats.get("needs_fix", 0) + review_stats.get("flagged", 0)
    if needs_fix > 0:
        flags.append(f"folios_flagged:{needs_fix}")

    skills, mcps = route_processes(
        archetype=archetype,
        capabilities=caps,
        org_name=org,
        repo_name=resolved.name,
    )

    return RepoSnapshot(
        org=org,
        name=resolved.name,
        path=str(resolved),
        archetype=archetype,
        capabilities=tuple(sorted(caps)),
        version=version,
        description=desc,
        medallion_path=medallion_path,
        has_git=git_info["has_git"],
        branch=branch,
        is_dirty=git_info["is_dirty"],
        dirty_count=git_info["dirty_count"],
        staged_count=git_info["staged_count"],
        unstaged_count=git_info["unstaged_count"],
        untracked_count=git_info["untracked_count"],
        ahead=git_info["ahead"],
        behind=git_info["behind"],
        stash_count=git_info["stash_count"],
        latest_tag=git_info["latest_tag"],
        last_commit_ts=git_info["last_commit_ts"],
        last_commit_subject=git_info["last_commit_subject"],
        has_docsrc=has_docsrc,
        has_docs=has_docs,
        docs_status=docs_status,
        docsrc_rst_count=rst_count,
        py_file_count=py_files,
        test_file_count=test_files,
        todo_count=todo_count,
        latest_log_date=latest_log,
        pdf_count=pdfs,
        folio_png_count=folio_pngs,
        folio_rst_count=folio_rsts,
        svg_count=docsrc_svgs + res_svgs,
        has_apparatus=has_apparatus,
        folio_review_stats=review_stats,
        book_subtrees=book_subtrees,
        video_package_count=vid_pkgs,
        youtube_published_count=yt_pub,
        press_series=press_series,
        press_stage=press_stage,
        health_flags=tuple(flags),
        governing_skills=skills,
        companion_mcp_servers=mcps,
    )


def discover_orgs(workspace_root: Path) -> list[Path]:
    """Return sorted organization directories directly under ``workspace_root``."""
    if not workspace_root.is_dir():
        return []
    orgs: list[Path] = []
    for entry in sorted(workspace_root.iterdir(), key=lambda p: p.name.casefold()):
        if not entry.is_dir() or entry.name.startswith(".") or entry.name in _SKIP_ORG_DIRS:
            continue
        if (entry / ".git").exists():
            continue
        orgs.append(entry)
    return orgs


def discover_org_repos(org_dir: Path, *, include_hidden_repos: bool = False) -> list[Path]:
    """Return sorted repository and standalone project directories under ``org_dir``."""
    if not org_dir.is_dir():
        return []
    repos: list[Path] = []
    for entry in sorted(org_dir.iterdir(), key=lambda p: p.name.casefold()):
        if entry.name in _SKIP_REPO_INFRA:
            continue
        if entry.is_symlink():
            # Skip cross-org symlink mirrors inside org folders to avoid double-counting
            continue
        if not entry.is_dir():
            continue
        if entry.name.startswith("."):
            if include_hidden_repos and (entry / ".git").exists():
                repos.append(entry)
            continue
        if (
            (entry / ".git").exists()
            or (entry / "pyproject.toml").exists()
            or _has_non_git_project_markers(entry)
        ):
            repos.append(entry)
    return repos


class CensusStore:
    """SQLite-backed mtime cache for fast multi-org repository census sweeps."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            if row is None or row[0] != str(CENSUS_SCHEMA_VERSION):
                conn.execute("DROP TABLE IF EXISTS repos")
                conn.execute(
                    """
                    CREATE TABLE repos (
                        path TEXT PRIMARY KEY,
                        org TEXT NOT NULL,
                        fingerprint TEXT NOT NULL,
                        scanned_at REAL NOT NULL,
                        payload TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)",
                    (str(CENSUS_SCHEMA_VERSION),),
                )

    def load_all(self) -> dict[str, tuple[str, RepoSnapshot]]:
        """Load all cached ``(fingerprint, RepoSnapshot)`` records keyed by resolved path."""
        out: dict[str, tuple[str, RepoSnapshot]] = {}
        with self._connect() as conn:
            rows = conn.execute("SELECT path, fingerprint, payload FROM repos").fetchall()
        for path_str, fp, payload in rows:
            try:
                out[path_str] = (fp, RepoSnapshot.from_dict(json.loads(payload)))
            except (json.JSONDecodeError, TypeError, ValueError):
                continue
        return out

    def upsert_many(self, records: Iterable[tuple[str, str, RepoSnapshot]]) -> None:
        """Persist freshly scanned snapshots into SQLite."""
        now = time.time()
        rows = [
            (path_str, snap.org, fp, now, json.dumps(snap.to_dict(), separators=(",", ":")))
            for path_str, fp, snap in records
        ]
        if not rows:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO repos(path, org, fingerprint, scanned_at, payload)
                VALUES (?, ?, ?, ?, ?)
                """,
                rows,
            )


def _count_org_todos(org_dir: Path) -> int:
    todos_dir = org_dir / "todos"
    if not todos_dir.is_dir():
        return 0
    return sum(
        1
        for p in todos_dir.rglob("*")
        if p.is_file()
        and p.suffix.lower() in {".rst", ".md"}
        and p.name.lower() not in {"index.rst", "index.md"}
    )


def _matches_filters(
    snap: RepoSnapshot,
    *,
    dirty: bool = False,
    non_main: bool = False,
    ahead: bool = False,
    missing_docs: bool = False,
    stale_docs: bool = False,
    has_todos: bool = False,
    archetype: str | None = None,
    capability: str | None = None,
    query: str | None = None,
    needs_attention: bool = False,
) -> bool:
    if dirty and not snap.is_dirty:
        return False
    if non_main and (not snap.branch or snap.branch in {"main", "master"}):
        return False
    if ahead and snap.ahead <= 0:
        return False
    if missing_docs and snap.docs_status != "missing":
        return False
    if stale_docs and snap.docs_status != "stale":
        return False
    if has_todos and snap.todo_count <= 0:
        return False
    if archetype and snap.archetype != archetype:
        return False
    if capability and capability not in snap.capabilities:
        return False
    if needs_attention and not snap.needs_attention:
        return False
    if query:
        q = query.casefold()
        hay = f"{snap.org}/{snap.name} {snap.archetype} {snap.description} {snap.press_series or ''}".casefold()
        if q not in hay:
            return False
    return True


def _sort_repos(repos: list[RepoSnapshot], sort_by: str) -> list[RepoSnapshot]:
    if sort_by == "recent":
        return sorted(repos, key=lambda r: (-r.last_commit_ts, r.org.casefold(), r.name.casefold()))
    if sort_by == "dirty":
        return sorted(repos, key=lambda r: (-r.dirty_count, r.org.casefold(), r.name.casefold()))
    if sort_by == "health":
        return sorted(
            repos,
            key=lambda r: (
                -len(r.health_flags),
                -r.dirty_count,
                -r.last_commit_ts,
                r.org.casefold(),
                r.name.casefold(),
            ),
        )
    if sort_by == "archetype":
        return sorted(repos, key=lambda r: (r.archetype, r.org.casefold(), r.name.casefold()))
    return sorted(repos, key=lambda r: (r.org.casefold(), r.name.casefold()))


def sweep_workspace(
    *,
    workspace_root: Path | None = None,
    org: str | None = None,
    dirty: bool = False,
    non_main: bool = False,
    ahead: bool = False,
    missing_docs: bool = False,
    stale_docs: bool = False,
    has_todos: bool = False,
    needs_attention: bool = False,
    archetype: str | None = None,
    capability: str | None = None,
    query: str | None = None,
    sort_by: str = "name",
    refresh: bool = False,
    config: ClerkConfig | None = None,
    max_workers: int = 8,
) -> WorkspaceSweepResult:
    """Sweep one org or the full workspace using the SQLite mtime cache.

    Args:
        workspace_root: Root directory containing org folders (defaults to ``~/PROJECTS``).
        org: Optional single organization name to scope the sweep.
        dirty: Include only dirty repositories.
        non_main: Include only repos checked out on a non-``main``/``master`` branch.
        ahead: Include only repos with unpushed commits ahead of upstream.
        missing_docs: Include only repos with ``docsrc/`` lacking built ``docs/index.html``.
        stale_docs: Include only repos whose ``docsrc/`` is newer than ``docs/index.html``.
        has_todos: Include only repos with open todo files.
        needs_attention: Include only repos with any active health flag.
        archetype: Filter by primary archetype (e.g. ``"codex"``, ``"code"``).
        capability: Filter by capability flag (e.g. ``"studio_video"``, ``"mcp_server"``).
        query: Case-insensitive substring query on org/name/archetype/description.
        sort_by: Sort order (``"name"``, ``"recent"``, ``"dirty"``, ``"health"``, ``"archetype"``).
        refresh: Ignore cached entries and rescan every repository.
        config: Optional :class:`ClerkConfig`.
        max_workers: Thread pool concurrency for cache misses.

    Returns:
        Structured :class:`WorkspaceSweepResult`.
    """
    t0 = time.perf_counter()
    cfg = config or load_config()
    ws_root = (workspace_root or cfg.projects_dir).expanduser().resolve()
    store = CensusStore(cfg.census_db_path)
    cached = {} if refresh else store.load_all()
    shelf_map, shelf_token = _load_press_shelf(ws_root)

    if org:
        target_org = ws_root / org
        org_dirs = [target_org] if target_org.is_dir() else []
    else:
        org_dirs = discover_orgs(ws_root)

    to_scan: list[tuple[Path, str, str, dict[str, str] | None]] = []
    all_snapshots: list[RepoSnapshot] = []
    cache_hits = 0

    for org_dir in org_dirs:
        for repo_dir in discover_org_repos(org_dir):
            resolved_str = str(repo_dir.resolve())
            shelf_entry = shelf_map.get(repo_dir.name) if org_dir.name == "geometor" else None
            fp = _compute_repo_fingerprint(repo_dir, shelf_token if shelf_entry else "")
            hit = cached.get(resolved_str)
            if hit is not None and hit[0] == fp:
                all_snapshots.append(hit[1])
                cache_hits += 1
            else:
                to_scan.append((repo_dir, org_dir.name, fp, shelf_entry))

    new_records: list[tuple[str, str, RepoSnapshot]] = []
    if to_scan:
        if len(to_scan) == 1 or max_workers <= 1:
            for repo_dir, org_name, fp, shelf_entry in to_scan:
                snap = scan_repo(repo_dir, org_name=org_name, shelf_entry=shelf_entry)
                all_snapshots.append(snap)
                new_records.append((snap.path, fp, snap))
        else:
            with ThreadPoolExecutor(max_workers=min(max_workers, len(to_scan))) as pool:
                futures = [
                    (
                        fp,
                        pool.submit(
                            scan_repo, repo_dir, org_name=org_name, shelf_entry=shelf_entry
                        ),
                    )
                    for repo_dir, org_name, fp, shelf_entry in to_scan
                ]
                for fp, fut in futures:
                    snap = fut.result()
                    all_snapshots.append(snap)
                    new_records.append((snap.path, fp, snap))
        store.upsert_many(new_records)

    # Compute org rollups over all discovered repos in scope
    by_org: dict[str, list[RepoSnapshot]] = {d.name: [] for d in org_dirs}
    for snap in all_snapshots:
        by_org.setdefault(snap.org, []).append(snap)

    org_summaries: list[OrgSummary] = []
    for org_dir in org_dirs:
        snaps = by_org.get(org_dir.name, [])
        arch_counts: dict[str, int] = {}
        for s in snaps:
            arch_counts[s.archetype] = arch_counts.get(s.archetype, 0) + 1
        org_summaries.append(
            OrgSummary(
                org=org_dir.name,
                path=str(org_dir.resolve()),
                repo_count=len(snaps),
                git_repo_count=sum(1 for s in snaps if s.has_git),
                dirty_count=sum(1 for s in snaps if s.is_dirty),
                non_main_count=sum(
                    1 for s in snaps if s.branch and s.branch not in {"main", "master"}
                ),
                ahead_count=sum(1 for s in snaps if s.ahead > 0),
                missing_docs_count=sum(1 for s in snaps if s.docs_status == "missing"),
                stale_docs_count=sum(1 for s in snaps if s.docs_status == "stale"),
                todo_count=sum(s.todo_count for s in snaps),
                org_todo_count=_count_org_todos(org_dir),
                archetype_counts=dict(sorted(arch_counts.items())),
            )
        )

    matched = [
        s
        for s in all_snapshots
        if _matches_filters(
            s,
            dirty=dirty,
            non_main=non_main,
            ahead=ahead,
            missing_docs=missing_docs,
            stale_docs=stale_docs,
            has_todos=has_todos,
            needs_attention=needs_attention,
            archetype=archetype,
            capability=capability,
            query=query,
        )
    ]
    matched = _sort_repos(matched, sort_by)

    total_arch: dict[str, int] = {}
    for s in all_snapshots:
        total_arch[s.archetype] = total_arch.get(s.archetype, 0) + 1

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return WorkspaceSweepResult(
        workspace_root=str(ws_root),
        org_filter=org,
        elapsed_ms=elapsed_ms,
        cache_hits=cache_hits,
        cache_misses=len(to_scan),
        total_repos=len(all_snapshots),
        matched_repos=len(matched),
        dirty_count=sum(1 for s in all_snapshots if s.is_dirty),
        non_main_count=sum(
            1 for s in all_snapshots if s.branch and s.branch not in {"main", "master"}
        ),
        ahead_count=sum(1 for s in all_snapshots if s.ahead > 0),
        missing_docs_count=sum(1 for s in all_snapshots if s.docs_status == "missing"),
        stale_docs_count=sum(1 for s in all_snapshots if s.docs_status == "stale"),
        total_todos=sum(s.todo_count for s in all_snapshots),
        archetype_counts=dict(sorted(total_arch.items())),
        orgs=tuple(org_summaries),
        repos=tuple(matched),
    )


def inspect_node(
    path: Path | str,
    *,
    include_children: bool = False,
    include_interactive: bool = True,
    refresh: bool = False,
    config: ClerkConfig | None = None,
) -> dict[str, Any]:
    """Produce a unified situational-awareness report for any node level.

    Works seamlessly at ``workspace``, ``org``, ``repo``, ``subtree``, ``file``,
    and arbitrary ``filesystem`` paths.

    Args:
        path: Target path to inspect.
        include_children: Include child directory/repo summaries when true.
        refresh: Force fresh repository scanning bypassing SQLite cache.
        config: Optional :class:`ClerkConfig`.

    Returns:
        JSON-serializable situational-awareness dictionary.
    """
    cfg = config or load_config()
    ctx = determine_context(path)
    report: dict[str, Any] = {
        "context": ctx.to_dict(),
    }

    if ctx.level == "workspace":
        sweep = sweep_workspace(
            workspace_root=ctx.workspace_root or ctx.path,
            refresh=refresh,
            config=cfg,
        )
        report["workspace"] = {
            "total_repos": sweep.total_repos,
            "dirty_count": sweep.dirty_count,
            "non_main_count": sweep.non_main_count,
            "ahead_count": sweep.ahead_count,
            "missing_docs_count": sweep.missing_docs_count,
            "stale_docs_count": sweep.stale_docs_count,
            "total_todos": sweep.total_todos,
            "archetype_counts": sweep.archetype_counts,
            "elapsed_ms": round(sweep.elapsed_ms, 2),
            "cache_hits": sweep.cache_hits,
            "cache_misses": sweep.cache_misses,
            "orgs": [o.to_dict() for o in sweep.orgs],
        }
        if include_children:
            report["repos"] = [r.to_dict() for r in sweep.repos]
    elif ctx.level == "org":
        sweep = sweep_workspace(
            workspace_root=ctx.workspace_root or ctx.path.parent,
            org=ctx.org_name,
            refresh=refresh,
            config=cfg,
        )
        report["org"] = sweep.orgs[0].to_dict() if sweep.orgs else {"org": ctx.org_name}
        report["elapsed_ms"] = round(sweep.elapsed_ms, 2)
        if include_children:
            report["repos"] = [r.to_dict() for r in sweep.repos]
    elif ctx.project_root is not None:
        ws_root = ctx.workspace_root or cfg.projects_dir
        shelf_map, _ = _load_press_shelf(ws_root)
        shelf_entry = shelf_map.get(ctx.project_root.name) if ctx.org_name == "geometor" else None
        snap = scan_repo(ctx.project_root, org_name=ctx.org_name, shelf_entry=shelf_entry)
        report["repo"] = snap.to_dict()
        from .inspect_tree import inspect_repo_subtrees

        report["subtrees"] = inspect_repo_subtrees(ctx.project_root)
        if include_children and ctx.path.is_dir():
            report["children"] = _list_dir_summary(ctx.path)
    else:
        if ctx.path.is_file():
            st = ctx.path.stat()
            report["file"] = {
                "name": ctx.path.name,
                "size_bytes": st.st_size,
                "mtime": st.st_mtime,
                "file_kind": ctx.file_kind,
            }
        elif ctx.path.is_dir():
            children = _list_dir_summary(ctx.path)
            report["directory"] = {
                "entry_count": len(children),
                "dir_count": sum(1 for c in children if c["is_dir"]),
                "file_count": sum(1 for c in children if not c["is_dir"]),
            }
            if include_children:
                report["children"] = children

    from .actions.registry import (
        get_default_registry,
        recommend_action_ids,
        summarize_action_groups,
    )

    reg = get_default_registry()
    action_specs = reg.list_for_context(ctx, include_interactive=include_interactive)
    report["available_actions"] = [spec.to_dict() for spec in action_specs]
    report["action_groups"] = summarize_action_groups(action_specs)
    report["recommended_actions"] = recommend_action_ids(
        ctx,
        action_specs,
        repo_info=report.get("repo") if isinstance(report.get("repo"), dict) else None,
    )

    return report


def _list_dir_summary(directory: Path, limit: int = 200) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        entries = sorted(
            os.scandir(directory),
            key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.casefold()),
        )
    except OSError:
        return items
    for entry in entries[:limit]:
        if entry.name.startswith("."):
            continue
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
            st = entry.stat(follow_symlinks=False)
            items.append(
                {
                    "name": entry.name,
                    "path": entry.path,
                    "is_dir": is_dir,
                    "size_bytes": 0 if is_dir else st.st_size,
                    "mtime": st.st_mtime,
                }
            )
        except OSError:
            continue
    return items
