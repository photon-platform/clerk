"""FastAPI ASGI application for ``clerkd`` (Ranger-in-the-Browser + Human-AI API + SSE)."""

from __future__ import annotations

import ast
import asyncio
import contextlib
import mimetypes
import os
import re
import signal
import subprocess
import threading
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import (
    FileResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)

from .. import __version__
from ..actions.registry import (
    get_default_registry,
    recommend_action_ids,
    summarize_action_groups,
)
from ..census import inspect_node, scan_repo, sweep_workspace
from ..config import (
    ClerkConfig,
    delete_user_bookmark,
    load_config,
    load_merged_bookmarks,
    load_openers,
    load_services,
    save_user_bookmark,
)
from ..context import classify_file_kind, determine_context
from ..doctor import run_doctor
from ..focus import DEFAULT_SLOT, clear_focus, get_focus, list_focus_slots, set_focus
from ..fs import (
    copy_paths,
    create_dir,
    create_file,
    flatten_tree,
    move_paths,
    rename_path,
    trash_paths,
)
from ..git_ops import (
    git_checkout,
    git_commit,
    git_commit_diff,
    git_discard,
    git_file_diff,
    git_stage,
    git_stash,
    git_sync,
    git_unstage,
    git_workbench_status,
)
from ..inspect_tree import inspect_docsrc_tree, inspect_resources_tree, inspect_src_tree
from ..launchers import (
    build_site_url,
    execute_open_option,
    get_folio_session,
    launch_folio_viewer,
    launch_site_viewer,
    list_folio_sessions,
    list_open_options,
    resolve_site_root,
    stop_folio_session,
)
from ..media import query_media
from ..search import grep_content, search_files_and_repos
from ..service import (
    control_service,
    install_service,
    launch_service_window,
    probe_service_health,
    service_logs,
)
from ..system import build_system_dashboard, scan_directory_sizes
from ..track.core import _get_summary, archive_todo_file, create_todo_file, get_todos
from ..viewer.files import find_paired_raster, find_repo_css
from ..viewer.styles import BASE_SHADOW_CSS, StyleEngine, get_theme_css
from ..viewer.svg_utils import extract_svg_metadata, read_svg_text, scope_inline_svg_styles
from .events import EventBus, watch_focus_file
from .highlight import highlight_source
from .models import (
    BookmarkSetRequest,
    ClipboardSetRequest,
    FocusSetRequest,
    FolioLaunchRequest,
    FolioStopRequest,
    FsCreateRequest,
    FsRenameRequest,
    FsTransferRequest,
    FsTrashRequest,
    GitCheckoutRequest,
    GitCommitRequest,
    GitDiscardRequest,
    GitPathsRequest,
    GitStashRequest,
    GitSyncRequest,
    OpenExternalRequest,
    RunActionRequest,
    SiteLaunchRequest,
    TodoArchiveRequest,
    TodoCreateRequest,
)

__all__ = ["create_app"]

WEB_DIR: Path = Path(__file__).resolve().parent.parent / "web"

_TEXT_PREVIEW_EXTS = frozenset(
    {
        ".py",
        ".pyi",
        ".rst",
        ".md",
        ".markdown",
        ".txt",
        ".toml",
        ".yaml",
        ".yml",
        ".json",
        ".jsonl",
        ".css",
        ".scss",
        ".js",
        ".mjs",
        ".cjs",
        ".jsx",
        ".ts",
        ".tsx",
        ".html",
        ".htm",
        ".j2",
        ".jinja",
        ".jinja2",
        ".xml",
        ".sh",
        ".bash",
        ".zsh",
        ".fish",
        ".scr",
        ".csml",
        ".csv",
        ".tsv",
        ".conf",
        ".ini",
        ".cfg",
        ".service",
        ".timer",
        ".socket",
        ".desktop",
        ".tex",
        ".bib",
        ".rs",
        ".sql",
        ".diff",
        ".patch",
        ".env",
        ".log",
        ".lock",
        ".gitignore",
    }
)

_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif"})
_SVG_EXTS = frozenset({".svg", ".svgz"})
_VIDEO_EXTS = frozenset({".mp4", ".mkv", ".mov", ".webm", ".avi"})
_AUDIO_EXTS = frozenset({".wav", ".flac", ".ogg", ".mp3", ".m4a", ".opus"})

_SVG_HREF_RE = re.compile(
    r"""(?P<prefix><(?:image|feImage)\b[^>]*?\b(?:xlink:)?href\s*=\s*)(?P<quote>["'])(?P<href>[^"']+)(?P=quote)""",
    re.IGNORECASE | re.DOTALL,
)


def _rewrite_svg_hrefs_for_http(svg_text: str, svg_path: Path) -> str:
    """Rewrite relative ``<image href="...">`` paths to ``/api/raw?path=...``."""

    def _resolve_asset(rel: str) -> Path | None:
        candidate = (svg_path.parent / rel).resolve()
        if candidate.is_file():
            return candidate
        parts = svg_path.parent.parts
        if "docsrc" in parts:
            idx = len(parts) - 1 - parts[::-1].index("docsrc")
            mirror = (Path(*parts[:idx], "resources", *parts[idx + 1 :]) / rel).resolve()
            if mirror.is_file():
                return mirror
        return None

    def _replace(match: re.Match[str]) -> str:
        href = match.group("href").strip()
        if not href or href.startswith(("data:", "http://", "https://", "svxiv://", "#", "/")):
            return match.group(0)
        resolved = _resolve_asset(href)
        if resolved is None:
            return match.group(0)
        url = f"/api/raw?path={quote(str(resolved), safe='')}"
        return f"{match.group('prefix')}{match.group('quote')}{url}{match.group('quote')}"

    cleaned = re.sub(r"^\s*<\?xml[^?]*\?>\s*", "", svg_text)
    cleaned = re.sub(r"^\s*<!DOCTYPE[^>]*>\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = _SVG_HREF_RE.sub(_replace, cleaned)
    return scope_inline_svg_styles(cleaned)


def _extract_python_symbols(text: str) -> list[dict[str, Any]]:
    symbols: list[dict[str, Any]] = []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return symbols
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [
                {"name": item.name, "line": item.lineno}
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            symbols.append(
                {"kind": "class", "name": node.name, "line": node.lineno, "methods": methods}
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append({"kind": "function", "name": node.name, "line": node.lineno})
    return symbols


def _extract_doc_headings(text: str, ext: str) -> list[dict[str, Any]]:
    headings: list[dict[str, Any]] = []
    lines = text.splitlines()
    if ext == ".md":
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                headings.append({"text": stripped.lstrip("#").strip(), "line": idx})
    else:
        for i in range(len(lines) - 1):
            cur = lines[i].strip()
            nxt = lines[i + 1].strip()
            if cur and nxt and len(nxt) >= len(cur) and len(set(nxt)) == 1 and nxt[0] in "=-~^\"`":
                headings.append({"text": cur, "line": i + 1})
    return headings[:40]


def _list_directory_entries(
    directory: Path,
    *,
    show_hidden: bool = False,
    limit: int = 2000,
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    try:
        with os.scandir(directory) as it:
            scanned = list(it)
    except OSError:
        return entries

    def _sort_key(e: os.DirEntry[str]) -> tuple[bool, str]:
        try:
            is_dir = e.is_dir(follow_symlinks=True)
        except OSError:
            is_dir = False
        return (not is_dir, e.name.casefold())

    scanned.sort(key=_sort_key)
    for entry in scanned:
        if not show_hidden and entry.name.startswith("."):
            continue
        try:
            is_dir = entry.is_dir(follow_symlinks=True)
            is_symlink = entry.is_symlink()
            st = entry.stat(follow_symlinks=True)
        except OSError:
            continue
        fpath = Path(entry.path)
        entries.append(
            {
                "name": entry.name,
                "path": str(fpath.resolve()) if not is_symlink else str(fpath),
                "is_dir": is_dir,
                "is_symlink": is_symlink,
                "size_bytes": 0 if is_dir else st.st_size,
                "mtime": st.st_mtime,
                "file_kind": "dir" if is_dir else classify_file_kind(fpath),
                "has_git": is_dir and (fpath / ".git").exists(),
            }
        )
        if len(entries) >= limit:
            break
    return entries


def create_app(config: ClerkConfig | None = None) -> FastAPI:
    """Build and configure the FastAPI ASGI application for ``clerkd``.

    Args:
        config: Optional :class:`ClerkConfig` override (ideal for isolated tests).

    Returns:
        Configured :class:`FastAPI` instance.
    """
    cfg = config or load_config()
    bus = EventBus()
    style_engine = StyleEngine()
    clipboard: dict[str, Any] = {"mode": "clear", "paths": []}
    active_runs: dict[str, dict[str, Any]] = {}
    runs_lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        bus.bind_loop(asyncio.get_running_loop())
        watcher = asyncio.create_task(watch_focus_file(bus, cfg.focus_file_path))
        try:
            yield
        finally:
            with runs_lock:
                for run_meta in active_runs.values():
                    proc = run_meta.get("proc")
                    if proc is not None and proc.poll() is None:
                        with contextlib.suppress(OSError):
                            os.killpg(proc.pid, signal.SIGTERM)
                active_runs.clear()
            bus.close_all()
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher

    app = FastAPI(
        title="PHOTON Clerk API (clerkd)",
        description=(
            "Unified Situational Awareness, Context-Aware Action Registry, "
            "Ranger-in-the-Browser File Operations, Custom-CSS SVG Engine, "
            "and Bidirectional Human-AI Focus API across ~/PROJECTS."
        ),
        version=__version__,
        lifespan=lifespan,
    )

    # ---- Static Web UI ----
    _NO_CACHE_HEADERS = {
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache",
        "Expires": "0",
    }

    def _web_asset_stamp() -> str:
        """Compute a fast cache-busting stamp from the newest file under ``WEB_DIR``."""
        newest = 0
        try:
            for item in WEB_DIR.rglob("*"):
                if item.is_file():
                    newest = max(newest, item.stat().st_mtime_ns)
        except OSError:
            pass
        return f"{__version__}-{newest}"

    @app.get("/", include_in_schema=False)
    def index() -> Response:
        stamp = _web_asset_stamp()
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        html = html.replace('href="/static/clerk.css"', f'href="/static/v/{stamp}/clerk.css"')
        html = html.replace('src="/static/clerk.js"', f'src="/static/v/{stamp}/clerk.js"')
        return Response(
            content=html,
            media_type="text/html; charset=utf-8",
            headers=_NO_CACHE_HEADERS,
        )

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> FileResponse:
        logo = WEB_DIR / "logo.png"
        if not logo.is_file():
            raise HTTPException(status_code=404, detail="Favicon not found")
        return FileResponse(logo, media_type="image/png")

    def _serve_web_static(filename: str) -> FileResponse:
        target = (WEB_DIR / filename).resolve()
        if not target.is_relative_to(WEB_DIR.resolve()) or not target.is_file():
            raise HTTPException(status_code=404, detail="Static file not found")
        mime, _ = mimetypes.guess_type(str(target))
        if target.suffix.lower() in {".js", ".mjs"}:
            mime = "application/javascript; charset=utf-8"
        return FileResponse(
            target,
            media_type=mime or "application/octet-stream",
            headers=_NO_CACHE_HEADERS,
        )

    @app.get("/static/v/{stamp}/{filename:path}", include_in_schema=False)
    def web_static_versioned(stamp: str, filename: str) -> FileResponse:
        _ = stamp
        return _serve_web_static(filename)

    @app.get("/static/{filename:path}", include_in_schema=False)
    def web_static(filename: str) -> FileResponse:
        return _serve_web_static(filename)

    # ---- Built-In Static Website Serving (/site/<org>/<repo>/...) ----
    def _resolve_repo_for_site(org: str, repo: str) -> Path:
        if "/" in org or "\\" in org or "/" in repo or "\\" in repo or org in {".", ".."} or repo in {".", ".."}:
            raise HTTPException(status_code=404, detail="Invalid repository path")
        ws_root = cfg.projects_dir.expanduser().resolve()
        repo_dir = (ws_root / org / repo).resolve()
        if not repo_dir.is_relative_to(ws_root) or not repo_dir.is_dir():
            raise HTTPException(status_code=404, detail=f"Repository not found: {org}/{repo}")
        return repo_dir

    @app.get("/site/{org}/{repo}", include_in_schema=False)
    def serve_site_root_redirect(org: str, repo: str) -> RedirectResponse:
        _resolve_repo_for_site(org, repo)
        return RedirectResponse(
            url=f"/site/{quote(org, safe='')}/{quote(repo, safe='')}/",
            status_code=307,
        )

    @app.get("/site/{org}/{repo}/{subpath:path}", include_in_schema=False)
    def serve_repo_site(org: str, repo: str, subpath: str = "") -> Response:
        repo_dir = _resolve_repo_for_site(org, repo)
        site_root = resolve_site_root(repo_dir)
        if site_root is None:
            raise HTTPException(
                status_code=404,
                detail=f"No built website found in {org}/{repo} (docs/index.html missing). Run Build Docs first.",
            )

        clean_sub = subpath.lstrip("/")
        if not clean_sub or clean_sub.endswith("/"):
            candidate = (site_root / clean_sub / "index.html").resolve()
        else:
            candidate = (site_root / clean_sub).resolve()

        site_root_resolved = site_root.resolve()
        if not candidate.is_relative_to(site_root_resolved):
            raise HTTPException(status_code=404, detail="Path outside site root")

        if candidate.is_dir():
            if not subpath.endswith("/"):
                encoded_sub = "/".join(quote(seg, safe="") for seg in clean_sub.split("/"))
                return RedirectResponse(
                    url=f"/site/{quote(org, safe='')}/{quote(repo, safe='')}/{encoded_sub}/",
                    status_code=307,
                )
            candidate = (candidate / "index.html").resolve()

        if not candidate.is_file() or not candidate.is_relative_to(site_root_resolved):
            raise HTTPException(status_code=404, detail=f"Site file not found: {subpath or 'index.html'}")

        ext = candidate.suffix.lower()
        headers = {"Cache-Control": "no-cache"}
        if ext == ".svgz":
            headers["Content-Encoding"] = "gzip"
            return FileResponse(candidate, media_type="image/svg+xml", headers=headers)
        mime, _ = mimetypes.guess_type(str(candidate))
        if ext == ".svg":
            mime = "image/svg+xml"
        elif ext in {".html", ".htm"}:
            mime = "text/html; charset=utf-8"
        elif ext == ".css":
            mime = "text/css; charset=utf-8"
        elif ext in {".js", ".mjs"}:
            mime = "application/javascript; charset=utf-8"
        elif ext == ".woff2":
            mime = "font/woff2"
        return FileResponse(candidate, media_type=mime or "application/octet-stream", headers=headers)

    # ---- Health & Configuration ----
    @app.get("/api/health", tags=["system"])
    def api_health() -> dict[str, Any]:
        return {
            "ok": True,
            "service": "clerkd",
            "version": __version__,
            "projects_dir": str(cfg.projects_dir),
            "sse_subscribers": bus.subscriber_count,
        }

    @app.get("/api/config", tags=["system"])
    def api_config() -> dict[str, Any]:
        merged_cfg = cfg.to_dict()
        merged_cfg["bookmarks"] = load_merged_bookmarks(cfg)
        return {
            "config": merged_cfg,
            "openers": [o.to_dict() for o in load_openers(cfg)],
            "services": [s.to_dict() for s in load_services(cfg)],
        }

    # ---- Global Fuzzy Finder, Ripgrep Search & Custom Bookmarks ----
    @app.get("/api/search/quick", tags=["search"])
    def api_search_quick(
        q: str = Query(default=""),
        path: str | None = Query(default=None),
        limit: int = Query(default=60, ge=5, le=200),
    ) -> dict[str, Any]:
        return search_files_and_repos(q, scope_path=path, config=cfg, limit=limit)

    @app.get("/api/search/grep", tags=["search"])
    def api_search_grep(
        q: str = Query(...),
        path: str | None = Query(default=None),
        glob: str | None = Query(default=None),
        case_sensitive: bool = Query(default=False),
        limit: int = Query(default=120, ge=5, le=400),
    ) -> dict[str, Any]:
        scope = Path(path).expanduser().resolve() if path else cfg.projects_dir
        if not scope.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {path}")
        return grep_content(
            q,
            scope_path=scope,
            glob=glob,
            case_sensitive=case_sensitive,
            limit=limit,
        )

    @app.post("/api/bookmarks", tags=["system"])
    def api_bookmarks_set(req: BookmarkSetRequest) -> dict[str, Any]:
        target = Path(req.path).expanduser().resolve()
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {req.path}")
        res = save_user_bookmark(req.key, target, config=cfg)
        if res.get("ok"):
            bus.publish("bookmarks_updated", {"bookmarks": res["bookmarks"]})
        return res

    @app.delete("/api/bookmarks/{key}", tags=["system"])
    def api_bookmarks_delete(key: str) -> dict[str, Any]:
        res = delete_user_bookmark(key, config=cfg)
        if res.get("ok"):
            bus.publish("bookmarks_updated", {"bookmarks": res["bookmarks"]})
        return res

    # ---- Situational Awareness & Fleet Sweep ----
    @app.get("/api/inspect", tags=["awareness"])
    def api_inspect(
        path: str | None = Query(default=None),
        include_children: bool = Query(default=False),
        refresh: bool = Query(default=False),
    ) -> dict[str, Any]:
        target = Path(path).expanduser() if path else cfg.projects_dir
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {target}")
        report = inspect_node(
            target,
            include_children=include_children,
            include_interactive=True,
            refresh=refresh,
            config=cfg,
        )
        repo_data = report.get("repo")
        if isinstance(repo_data, dict) and repo_data.get("path"):
            repo_root = Path(repo_data["path"])
            site_root = resolve_site_root(repo_root)
            site_url = build_site_url(repo_root, projects_dir=cfg.projects_dir)
            report["site"] = {
                "available": site_root is not None and site_url is not None,
                "url": site_url,
                "site_root": str(site_root) if site_root else None,
            }
            report["folio_session"] = get_folio_session(repo_root, config=cfg)
        return report

    @app.get("/api/sweep", tags=["awareness"])
    def api_sweep(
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
        sort_by: str = "health",
        refresh: bool = False,
    ) -> dict[str, Any]:
        res = sweep_workspace(
            workspace_root=cfg.projects_dir,
            org=org,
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
            sort_by=sort_by,
            refresh=refresh,
            config=cfg,
        )
        return res.to_dict()

    # ---- Ranger Miller Listing & Rich Preview ----
    @app.get("/api/list", tags=["files"])
    def api_list(
        path: str | None = Query(default=None),
        show_hidden: bool = False,
        flatten: bool = False,
        limit: int = Query(default=2000, ge=1, le=10000),
    ) -> dict[str, Any]:
        resolved = (Path(path).expanduser() if path else cfg.projects_dir).resolve()
        if not resolved.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {path}")
        cur_dir = resolved.parent if resolved.is_file() else resolved
        parent_dir = cur_dir.parent if cur_dir.parent != cur_dir else None

        if flatten:
            flat = flatten_tree(cur_dir, include_hidden=show_hidden, limit=limit)
            items = [
                {
                    "name": e.rel_path,
                    "path": str(e.path),
                    "is_dir": False,
                    "is_symlink": False,
                    "size_bytes": e.size_bytes,
                    "mtime": e.mtime,
                    "file_kind": classify_file_kind(e.path),
                    "has_git": False,
                }
                for e in flat
            ]
        else:
            items = _list_directory_entries(cur_dir, show_hidden=show_hidden, limit=limit)

        parent_items = (
            _list_directory_entries(parent_dir, show_hidden=show_hidden, limit=500)
            if parent_dir is not None
            else []
        )
        ctx = determine_context(cur_dir)
        return {
            "path": str(cur_dir),
            "parent": str(parent_dir) if parent_dir else None,
            "flattened": flatten,
            "context": ctx.to_dict(),
            "parent_items": parent_items,
            "items": items,
        }

    @app.get("/api/preview", tags=["files"])
    def api_preview(path: str = Query(...)) -> dict[str, Any]:
        target = Path(path).expanduser().resolve()
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {path}")

        if target.is_dir():
            ctx = determine_context(target)
            payload: dict[str, Any] = {
                "kind": "directory",
                "path": str(target),
                "name": target.name,
                "context": ctx.to_dict(),
                "entries": _list_directory_entries(target, show_hidden=False, limit=120),
            }
            if ctx.level == "repo":
                payload["inspect"] = inspect_node(target, config=cfg)
            return payload

        ext = target.suffix.lower()
        st = target.stat()
        raw_url = f"/api/raw?path={quote(str(target), safe='')}"
        base: dict[str, Any] = {
            "path": str(target),
            "name": target.name,
            "size_bytes": st.st_size,
            "mtime": st.st_mtime,
            "file_kind": classify_file_kind(target),
            "raw_url": raw_url,
        }

        if ext in _SVG_EXTS:
            raw_svg = read_svg_text(target)
            meta = extract_svg_metadata(raw_svg, target)
            markup = _rewrite_svg_hrefs_for_http(raw_svg, target)
            repo_css = find_repo_css(target)
            repo_css_id = style_engine.register_repo_css(repo_css)
            paired = find_paired_raster(target)
            paired_url = f"/api/raw?path={quote(str(paired), safe='')}" if paired else None
            return {
                **base,
                "kind": "svg",
                "markup": markup,
                "profile": meta["profile"],
                "meta": meta,
                "repo_css_id": repo_css_id,
                "paired_url": paired_url,
            }

        if ext in _IMAGE_EXTS:
            return {**base, "kind": "image"}
        if ext in _VIDEO_EXTS:
            return {**base, "kind": "video"}
        if ext in _AUDIO_EXTS:
            return {**base, "kind": "audio"}
        if ext == ".pdf":
            return {**base, "kind": "pdf"}

        if ext in _TEXT_PREVIEW_EXTS or st.st_size < 131072:
            try:
                raw_bytes = target.read_bytes()[:131072]
                if b"\x00" not in raw_bytes:
                    text = raw_bytes.decode("utf-8", errors="replace")
                    highlighted_html, lexer_name, line_count = highlight_source(text, target.name)
                    out: dict[str, Any] = {
                        **base,
                        "kind": "text",
                        "language": ext.lstrip(".") or lexer_name.lower(),
                        "lexer": lexer_name,
                        "line_count": line_count,
                        "text": text,
                        "highlighted_html": highlighted_html,
                        "truncated": st.st_size > 131072,
                    }
                    if ext == ".py":
                        out["symbols"] = _extract_python_symbols(text)
                    elif ext in {".rst", ".md"}:
                        doc_headings = _extract_doc_headings(text, ext)
                        out["headings"] = [h["text"] for h in doc_headings]
                        out["heading_items"] = doc_headings
                    return out
            except OSError:
                pass

        return {**base, "kind": "binary"}

    @app.get("/api/raw", tags=["files"])
    def api_raw(path: str = Query(...)) -> FileResponse:
        target = Path(path).expanduser().resolve()
        if not target.is_file():
            raise HTTPException(status_code=404, detail=f"File not found: {path}")
        ext = target.suffix.lower()
        if ext == ".svgz":
            return FileResponse(
                target,
                media_type="image/svg+xml",
                headers={"Content-Encoding": "gzip"},
            )
        mime, _ = mimetypes.guess_type(str(target))
        if ext == ".svg":
            mime = "image/svg+xml"
        return FileResponse(target, media_type=mime or "application/octet-stream")

    # ---- Shared svxiv Custom-CSS Endpoints ----
    @app.get("/api/css/{channel:path}", tags=["viewer"])
    def api_css(channel: str) -> Response:
        parts = [p for p in channel.split("/") if p]
        if not parts:
            raise HTTPException(status_code=400, detail="Missing CSS channel")
        key = parts[0]
        if key == "base":
            css = BASE_SHADOW_CSS
        elif key == "theme" and len(parts) >= 2:
            css = get_theme_css(parts[1])
        elif key == "profile" and len(parts) >= 2:
            css = style_engine.get_profile_css(parts[1])
        elif key == "repo" and len(parts) >= 2:
            css = style_engine.get_repo_css(parts[1])
        else:
            raise HTTPException(status_code=404, detail=f"Unknown CSS channel: {channel}")
        return PlainTextResponse(css, media_type="text/css; charset=utf-8")

    # ---- Media & Todos ----
    @app.get("/api/media", tags=["media"])
    def api_media(
        path: str | None = Query(default=None),
        kind: str = Query(default="images"),
        preset: str = Query(default="all"),
        pattern: str | None = None,
        recursive: bool = True,
        limit: int = Query(default=2000, ge=1, le=20000),
    ) -> dict[str, Any]:
        res = query_media(
            path or str(cfg.projects_dir),
            kind=kind,
            preset=preset,
            pattern=pattern,
            recursive=recursive,
            limit=limit,
        )
        return res.to_dict()

    @app.get("/api/todos", tags=["awareness"])
    def api_todos(path: str | None = None) -> dict[str, Any]:
        base = Path(path).expanduser().resolve() if path else cfg.projects_dir
        todos_map = get_todos(base)
        items: list[dict[str, Any]] = []
        for proj, plist in sorted(todos_map.items()):
            for item in plist:
                enriched = dict(item)
                enriched["project"] = proj
                enriched["summary"] = _get_summary(item)
                items.append(enriched)
        items.sort(key=lambda x: (x["order"], x["project"], x["filename"]))
        return {"root": str(base), "total": len(items), "items": items}

    @app.post("/api/todos/create", tags=["awareness"])
    def api_todos_create(req: TodoCreateRequest) -> dict[str, Any]:
        target = Path(req.path).expanduser().resolve()
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {req.path}")
        ctx = determine_context(target)
        base = ctx.project_root or (target if target.is_dir() else target.parent)
        res = create_todo_file(
            base,
            req.title,
            order=req.order,
            body=req.body,
            ext=req.ext,
        )
        if res.get("ok"):
            bus.publish("todos_changed", {"path": res["file_path"]})
        return res

    @app.post("/api/todos/archive", tags=["awareness"])
    def api_todos_archive(req: TodoArchiveRequest) -> dict[str, Any]:
        res = archive_todo_file(Path(req.file_path))
        if res.get("ok"):
            bus.publish("todos_changed", {"path": res["archived_to"]})
        return res

    # ---- Interactive Git Workbench ----
    @app.get("/api/git/workbench", tags=["git"])
    def api_git_workbench(
        path: str | None = Query(default=None),
        commits: int = Query(default=30, ge=5, le=100),
    ) -> dict[str, Any]:
        target = Path(path).expanduser().resolve() if path else cfg.projects_dir
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {path}")
        return git_workbench_status(target, commit_limit=commits)

    @app.get("/api/git/diff", tags=["git"])
    def api_git_diff(
        path: str = Query(...),
        rel_path: str | None = Query(default=None),
        staged: bool = Query(default=False),
        commit: str | None = Query(default=None),
    ) -> dict[str, Any]:
        target = Path(path).expanduser().resolve()
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {path}")
        if commit:
            return git_commit_diff(target, commit)
        if not rel_path:
            raise HTTPException(status_code=400, detail="Provide 'rel_path' or 'commit'.")
        return git_file_diff(target, rel_path, staged=staged)

    @app.post("/api/git/stage", tags=["git"])
    def api_git_stage(req: GitPathsRequest) -> dict[str, Any]:
        res = git_stage(req.path, paths=req.paths, all_files=req.all_files)
        if res.get("ok"):
            bus.publish("git_changed", {"path": req.path})
        return res

    @app.post("/api/git/unstage", tags=["git"])
    def api_git_unstage(req: GitPathsRequest) -> dict[str, Any]:
        res = git_unstage(req.path, paths=req.paths, all_files=req.all_files)
        if res.get("ok"):
            bus.publish("git_changed", {"path": req.path})
        return res

    @app.post("/api/git/discard", tags=["git"])
    def api_git_discard(req: GitDiscardRequest) -> dict[str, Any]:
        res = git_discard(req.path, req.rel_path, dry_run=req.dry_run)
        if res.get("ok") and not req.dry_run:
            bus.publish("git_changed", {"path": req.path})
        return res

    @app.post("/api/git/commit", tags=["git"])
    def api_git_commit(req: GitCommitRequest) -> dict[str, Any]:
        res = git_commit(req.path, req.message, dry_run=req.dry_run)
        if res.get("ok") and not req.dry_run:
            bus.publish("git_changed", {"path": req.path})
        return res

    @app.post("/api/git/checkout", tags=["git"])
    def api_git_checkout(req: GitCheckoutRequest) -> dict[str, Any]:
        res = git_checkout(req.path, req.branch, create=req.create)
        if res.get("ok"):
            bus.publish("git_changed", {"path": req.path, "branch": req.branch})
        return res

    @app.post("/api/git/stash", tags=["git"])
    def api_git_stash(req: GitStashRequest) -> dict[str, Any]:
        res = git_stash(req.path, action=req.action, message=req.message)
        if res.get("ok"):
            bus.publish("git_changed", {"path": req.path})
        return res

    @app.post("/api/git/sync", tags=["git"])
    def api_git_sync(req: GitSyncRequest) -> dict[str, Any]:
        res = git_sync(req.path, action=req.action)
        if res.get("ok"):
            bus.publish("git_changed", {"path": req.path})
        return res

    # ---- Declarative Action Registry ----
    @app.get("/api/actions", tags=["actions"])
    def api_actions(
        path: str | None = Query(default=None),
        include_interactive: bool = True,
    ) -> dict[str, Any]:
        target = Path(path).expanduser().resolve() if path else cfg.projects_dir
        ctx = determine_context(target)
        reg = get_default_registry()
        specs = reg.list_for_context(ctx, include_interactive=include_interactive)
        repo_info: dict[str, Any] | None = None
        if ctx.project_root is not None:
            repo_info = scan_repo(ctx.project_root, org_name=ctx.org_name).to_dict()
        return {
            "path": str(ctx.path),
            "level": ctx.level,
            "archetype": ctx.archetype,
            "count": len(specs),
            "groups": summarize_action_groups(specs),
            "recommended_ids": recommend_action_ids(ctx, specs, repo_info=repo_info),
            "actions": [s.to_dict() for s in specs],
        }

    @app.post("/api/actions/run", tags=["actions"])
    def api_run_action(req: RunActionRequest) -> dict[str, Any]:
        ctx = determine_context(Path(req.path).expanduser().resolve())
        reg = get_default_registry()
        res = reg.execute(ctx, req.action_id, req.params, dry_run=req.dry_run)
        out = res.to_dict()
        bus.publish("action_completed", out)
        return out

    _NON_STREAM_PREFIXES = ("open.", "publish.site", "publish.folio", "publish.serve")

    @app.post("/api/actions/run_stream", tags=["actions"])
    def api_run_action_stream(req: RunActionRequest) -> dict[str, Any]:
        ctx = determine_context(Path(req.path).expanduser().resolve())
        reg = get_default_registry()
        run_id = uuid.uuid4().hex[:12]

        # Inspect dry-run plan to see if this is a blocking CLI subprocess command
        plan = reg.execute(ctx, req.action_id, req.params, dry_run=True)
        cmd = plan.data.get("command") if isinstance(plan.data, dict) else None
        cwd = plan.data.get("cwd") if isinstance(plan.data, dict) else None
        is_stream_cmd = (
            not req.dry_run
            and plan.ok
            and isinstance(cmd, list)
            and bool(cmd)
            and isinstance(cwd, str)
            and bool(cwd)
            and not req.action_id.startswith(_NON_STREAM_PREFIXES)
        )

        if is_stream_cmd:
            cmd_list = [str(c) for c in cmd]
            cwd_path = Path(cwd)

            def _stream_worker() -> None:
                t0 = time.monotonic()
                cancelled = False
                rc = -1
                bus.publish(
                    "action_stream",
                    {
                        "run_id": run_id,
                        "action_id": req.action_id,
                        "chunk": f"$ {' '.join(cmd_list)}\n",
                        "done": False,
                    },
                )
                try:
                    proc = subprocess.Popen(
                        cmd_list,
                        cwd=cwd_path,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        bufsize=1,
                        start_new_session=True,
                    )
                    with runs_lock:
                        active_runs[run_id] = {"proc": proc, "action_id": req.action_id, "cancelled": False}
                    assert proc.stdout is not None
                    for line in proc.stdout:
                        bus.publish(
                            "action_stream",
                            {
                                "run_id": run_id,
                                "action_id": req.action_id,
                                "chunk": line,
                                "done": False,
                            },
                        )
                    rc = proc.wait()
                    with runs_lock:
                        meta = active_runs.pop(run_id, {})
                        cancelled = bool(meta.get("cancelled"))
                except OSError as exc:
                    with runs_lock:
                        active_runs.pop(run_id, None)
                    bus.publish(
                        "action_stream",
                        {
                            "run_id": run_id,
                            "action_id": req.action_id,
                            "chunk": f"[error] {exc}\n",
                            "done": True,
                            "ok": False,
                            "returncode": -1,
                            "duration_ms": round((time.monotonic() - t0) * 1000.0, 1),
                            "summary": str(exc),
                        },
                    )
                    return

                elapsed = round((time.monotonic() - t0) * 1000.0, 1)
                ok = rc == 0 and not cancelled
                summary = (
                    f"{req.action_id}: cancelled"
                    if cancelled
                    else f"{req.action_id}: {'ok' if ok else f'failed (rc={rc})'}"
                )
                done_payload = {
                    "run_id": run_id,
                    "action_id": req.action_id,
                    "chunk": "",
                    "done": True,
                    "ok": ok,
                    "cancelled": cancelled,
                    "returncode": rc,
                    "duration_ms": elapsed,
                    "summary": summary,
                }
                bus.publish("action_stream", done_payload)
                bus.publish("action_completed", done_payload)

            threading.Thread(target=_stream_worker, daemon=True, name=f"clerk-run-{run_id}").start()
            return {
                "ok": True,
                "started": True,
                "streaming": True,
                "run_id": run_id,
                "action_id": req.action_id,
                "command": cmd_list,
            }

        # Non-subprocess or dry-run action: execute directly and publish completion
        res = reg.execute(ctx, req.action_id, req.params, dry_run=req.dry_run)
        out = res.to_dict()
        out["run_id"] = run_id
        out["streaming"] = False
        bus.publish("action_completed", out)
        return out

    @app.post("/api/actions/cancel/{run_id}", tags=["actions"])
    def api_cancel_action(run_id: str) -> dict[str, Any]:
        with runs_lock:
            meta = active_runs.get(run_id)
            if not meta:
                return {"ok": False, "run_id": run_id, "cancelled": False, "detail": "Run not active"}
            meta["cancelled"] = True
            proc = meta.get("proc")
        if proc is not None and proc.poll() is None:
            with contextlib.suppress(OSError):
                os.killpg(proc.pid, signal.SIGTERM)
        return {"ok": True, "run_id": run_id, "cancelled": True}

    # ---- Safe Ranger-Parity Filesystem Ops & Shared Clipboard ----
    @app.get("/api/clipboard", tags=["files"])
    def api_clipboard_get() -> dict[str, Any]:
        return dict(clipboard)

    @app.post("/api/clipboard", tags=["files"])
    def api_clipboard_set(req: ClipboardSetRequest) -> dict[str, Any]:
        if req.mode == "clear":
            clipboard["mode"] = "clear"
            clipboard["paths"] = []
        else:
            clipboard["mode"] = req.mode
            clipboard["paths"] = [str(Path(p).expanduser().resolve()) for p in req.paths]
        bus.publish("clipboard_updated", dict(clipboard))
        return dict(clipboard)

    @app.post("/api/fs/rename", tags=["files"])
    def api_fs_rename(req: FsRenameRequest) -> dict[str, Any]:
        res = rename_path(req.src, req.new_name, overwrite=req.overwrite, dry_run=req.dry_run)
        out = res.to_dict()
        if res.ok and not req.dry_run:
            bus.publish("fs_changed", out)
        return out

    @app.post("/api/fs/copy", tags=["files"])
    def api_fs_copy(req: FsTransferRequest) -> dict[str, Any]:
        res = copy_paths(req.sources, req.dest_dir, overwrite=req.overwrite, dry_run=req.dry_run)
        out = res.to_dict()
        if res.ok and not req.dry_run:
            bus.publish("fs_changed", out)
        return out

    @app.post("/api/fs/move", tags=["files"])
    def api_fs_move(req: FsTransferRequest) -> dict[str, Any]:
        res = move_paths(req.sources, req.dest_dir, overwrite=req.overwrite, dry_run=req.dry_run)
        out = res.to_dict()
        if res.ok and not req.dry_run:
            bus.publish("fs_changed", out)
        return out

    @app.post("/api/fs/mkdir", tags=["files"])
    def api_fs_mkdir(req: FsCreateRequest) -> dict[str, Any]:
        res = create_dir(req.parent, req.name, dry_run=req.dry_run)
        out = res.to_dict()
        if res.ok and not req.dry_run:
            bus.publish("fs_changed", out)
        return out

    @app.post("/api/fs/touch", tags=["files"])
    def api_fs_touch(req: FsCreateRequest) -> dict[str, Any]:
        res = create_file(
            req.parent,
            req.name,
            content=req.content,
            overwrite=req.overwrite,
            dry_run=req.dry_run,
        )
        out = res.to_dict()
        if res.ok and not req.dry_run:
            bus.publish("fs_changed", out)
        return out

    @app.post("/api/fs/trash", tags=["files"])
    def api_fs_trash(req: FsTrashRequest) -> dict[str, Any]:
        res = trash_paths(req.paths, dry_run=req.dry_run)
        out = res.to_dict()
        if res.ok and not req.dry_run:
            bus.publish("fs_changed", out)
        return out

    # ---- Named Human-AI Focus Slots ----
    @app.get("/api/focus", tags=["focus"])
    def api_focus_get(slot: str | None = None) -> dict[str, Any]:
        if slot:
            entry = get_focus(slot, focus_file=cfg.focus_file_path)
            return entry.to_dict() if entry else {"slot": slot, "empty": True}
        slots = list_focus_slots(focus_file=cfg.focus_file_path)
        return {"slots": {k: v.to_dict() for k, v in slots.items()}, "count": len(slots)}

    @app.post("/api/focus", tags=["focus"])
    def api_focus_set(req: FocusSetRequest) -> dict[str, Any]:
        entry = set_focus(
            req.path,
            selected_paths=req.selected_paths,
            note=req.note,
            slot=req.slot or DEFAULT_SLOT,
            source=req.source,
            focus_file=cfg.focus_file_path,
        )
        out = entry.to_dict()
        bus.publish("focus_updated", {"slot": entry.slot, "entry": out})
        return out

    @app.delete("/api/focus/{slot}", tags=["focus"])
    def api_focus_clear(slot: str) -> dict[str, Any]:
        removed = clear_focus(slot, focus_file=cfg.focus_file_path)
        bus.publish("focus_updated", {"slot": slot, "cleared": removed})
        return {"cleared": removed, "slot": slot}

    # ---- External Desktop Launchers & Ranger-Style Open With (r) ----
    @app.get("/api/open/options", tags=["system"])
    def api_open_options(path: str = Query(...)) -> dict[str, Any]:
        target = Path(path).expanduser().resolve()
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {path}")
        options = list_open_options(target, config=cfg)
        return {
            "path": str(target),
            "name": target.name,
            "is_dir": target.is_dir(),
            "count": len(options),
            "options": options,
        }

    @app.post("/api/open", tags=["system"])
    def api_open_external(req: OpenExternalRequest) -> dict[str, Any]:
        target = Path(req.path).expanduser().resolve()
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {req.path}")
        if req.custom_cmd or req.option_id:
            return execute_open_option(
                target,
                option_id=req.option_id,
                custom_cmd=req.custom_cmd,
                paths=req.paths or None,
                config=cfg,
                dry_run=req.dry_run,
            )
        return execute_open_option(
            target,
            option_id=req.mode,
            paths=req.paths or None,
            config=cfg,
            dry_run=req.dry_run,
        )

    @app.get("/api/tree/src", tags=["awareness"])
    def api_tree_src(path: str = Query(...)) -> dict[str, Any]:
        target = Path(path).expanduser().resolve()
        if not target.is_dir():
            raise HTTPException(status_code=404, detail=f"Directory not found: {path}")
        ctx = determine_context(target)
        return inspect_src_tree(target, repo_root=ctx.project_root)

    @app.get("/api/tree/docsrc", tags=["awareness"])
    def api_tree_docsrc(path: str = Query(...)) -> dict[str, Any]:
        target = Path(path).expanduser().resolve()
        if not target.is_dir():
            raise HTTPException(status_code=404, detail=f"Directory not found: {path}")
        ctx = determine_context(target)
        tree = inspect_docsrc_tree(target, repo_root=ctx.project_root)
        repo_root = Path(tree["repo_root"])
        site_url = build_site_url(repo_root, projects_dir=cfg.projects_dir)
        tree["site_url"] = site_url
        tree["folio_session"] = get_folio_session(repo_root, config=cfg)
        if site_url:
            for pg in tree.get("pages") or []:
                built_rel = pg.get("built_rel")
                if built_rel:
                    pg["site_page_url"] = build_site_url(
                        repo_root,
                        projects_dir=cfg.projects_dir,
                        subpath=built_rel,
                    )
        return tree

    @app.get("/api/tree/resources", tags=["awareness"])
    def api_tree_resources(path: str = Query(...)) -> dict[str, Any]:
        target = Path(path).expanduser().resolve()
        if not target.is_dir():
            raise HTTPException(status_code=404, detail=f"Directory not found: {path}")
        ctx = determine_context(target)
        tree = inspect_resources_tree(target, repo_root=ctx.project_root)
        repo_root = Path(tree["repo_root"])
        tree["folio_session"] = get_folio_session(repo_root, config=cfg)
        return tree

    # ---- Built-In Site & Folio Viewer Launchers ----
    @app.post("/api/site/launch", tags=["services"])
    def api_site_launch(req: SiteLaunchRequest) -> dict[str, Any]:
        target_path = Path(req.path).expanduser().resolve()
        if not target_path.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {req.path}")
        ctx = determine_context(target_path)
        repo_root = ctx.project_root or (target_path if target_path.is_dir() else target_path.parent)
        return launch_site_viewer(
            repo_root,
            target=req.target,
            subpath=req.subpath,
            new_window=req.new_window,
            config=cfg,
        )

    @app.get("/api/folio/sessions", tags=["services"])
    def api_folio_sessions() -> dict[str, Any]:
        sessions = list_folio_sessions(config=cfg)
        return {"count": len(sessions), "sessions": sessions}

    @app.post("/api/folio/launch", tags=["services"])
    def api_folio_launch(req: FolioLaunchRequest) -> dict[str, Any]:
        target_path = Path(req.path).expanduser().resolve()
        if not target_path.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {req.path}")
        ctx = determine_context(target_path)
        repo_root = ctx.project_root or (target_path if target_path.is_dir() else target_path.parent)
        res = launch_folio_viewer(
            repo_root,
            target=req.target,
            port=req.port,
            new_window=req.new_window,
            config=cfg,
        )
        if res.get("ok"):
            bus.publish("folio_sessions_updated", {"sessions": list_folio_sessions(config=cfg)})
        return res

    @app.post("/api/folio/stop", tags=["services"])
    def api_folio_stop(req: FolioStopRequest) -> dict[str, Any]:
        if req.port is None and not req.path:
            raise HTTPException(status_code=400, detail="Provide either 'path' or 'port'")
        key: Path | int
        if req.port is not None:
            key = req.port
        else:
            target_path = Path(req.path or "").expanduser().resolve()
            ctx = determine_context(target_path)
            key = ctx.project_root or target_path
        res = stop_folio_session(key, config=cfg)
        if res.get("ok"):
            bus.publish("folio_sessions_updated", {"sessions": list_folio_sessions(config=cfg)})
        return res

    # ---- System, Home & Root Dashboards + Directory Disk Usage ----
    @app.get("/api/system/dashboard", tags=["system"])
    def api_system_dashboard(
        path: str | None = Query(default=None),
        refresh: bool = Query(default=False),
    ) -> dict[str, Any]:
        target = Path(path).expanduser() if path else Path.home()
        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {target}")
        return build_system_dashboard(target, config=cfg, refresh=refresh)

    @app.get("/api/system/sizes", tags=["system"])
    def api_system_sizes(
        path: str | None = Query(default=None),
        include_hidden: bool = Query(default=True),
        max_items: int = Query(default=30, ge=5, le=200),
        refresh: bool = Query(default=False),
    ) -> dict[str, Any]:
        target = Path(path).expanduser() if path else Path.home()
        if not target.is_dir():
            raise HTTPException(status_code=404, detail=f"Directory not found: {target}")
        return scan_directory_sizes(
            target,
            max_items=max_items,
            include_hidden=include_hidden,
            refresh=refresh,
        )

    # ---- Managed Services Portal & Doctor ----
    @app.get("/api/doctor", tags=["system"])
    def api_doctor() -> dict[str, Any]:
        return run_doctor(cfg)

    @app.get("/api/services", tags=["services"])
    def api_services_list() -> dict[str, Any]:
        specs = load_services(cfg)
        return {
            "services": [{**s.to_dict(), "status": probe_service_health(s)} for s in specs],
        }

    @app.post("/api/services/{service_id}/launch", tags=["services"])
    def api_service_launch(service_id: str, new_window: bool = False) -> dict[str, Any]:
        specs = {s.id: s for s in load_services(cfg)}
        spec = specs.get(service_id)
        if spec is None:
            raise HTTPException(status_code=404, detail=f"Unknown service: {service_id}")
        return launch_service_window(spec, new_window=new_window, detach=True)

    @app.post("/api/services/{service_id}/install", tags=["services"])
    def api_service_install(service_id: str, no_start: bool = False) -> dict[str, Any]:
        specs = {s.id: s for s in load_services(cfg)}
        spec = specs.get(service_id)
        if spec is None:
            raise HTTPException(status_code=404, detail=f"Unknown service: {service_id}")
        return install_service(spec, enable=not no_start, start=not no_start)

    @app.post("/api/services/{service_id}/{verb}", tags=["services"])
    def api_service_control(service_id: str, verb: str) -> dict[str, Any]:
        return control_service(service_id, verb)

    @app.get("/api/services/{service_id}/logs", tags=["services"])
    def api_service_logs(service_id: str, lines: int = Query(default=80, ge=1, le=500)) -> dict[str, Any]:
        return service_logs(service_id, lines=lines)

    # ---- Multi-Tab Live SSE Stream ----
    @app.get("/api/events", tags=["events"])
    async def api_events() -> StreamingResponse:
        return StreamingResponse(
            bus.subscribe(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return app
