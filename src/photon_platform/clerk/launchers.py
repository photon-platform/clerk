"""Built-in static website serving helpers and managed Folio Review session lifecycle."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .config import ClerkConfig, load_config, load_openers, resolve_opener
from .context import determine_context

__all__ = [
    "build_site_url",
    "ensure_folio_server",
    "execute_open_option",
    "find_repo_icon",
    "get_folio_session",
    "launch_folio_viewer",
    "launch_site_viewer",
    "list_folio_sessions",
    "list_open_options",
    "make_gtk_app_id",
    "open_url_in_browser",
    "resolve_site_root",
    "stop_folio_session",
]

_SESSION_LOCK = threading.Lock()
_DEFAULT_FOLIO_PORT_START = 5050
_DEFAULT_FOLIO_PORT_END = 5100

_BROWSER_CANDIDATES: tuple[str, ...] = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "firefox",
    "xdg-open",
)


def make_gtk_app_id(prefix: str, *parts: str) -> str:
    """Build a valid GLib/GTK reverse-DNS ``application_id`` from arbitrary repo segments."""
    segments = [p for p in prefix.split(".") if p]
    for raw in parts:
        cleaned = re.sub(r"[^A-Za-z0-9_]", "_", str(raw).strip())
        cleaned = re.sub(r"_+", "_", cleaned).strip("_") or "app"
        if cleaned[0].isdigit():
            cleaned = f"_{cleaned}"
        segments.append(cleaned)
    return ".".join(segments)


def resolve_site_root(repo_root: Path | str) -> Path | None:
    """Return the servable HTML root for ``repo_root`` (``docs/`` first, then repo root)."""
    root = Path(repo_root).expanduser().resolve()
    docs_dir = root / "docs"
    if (docs_dir / "index.html").is_file():
        return docs_dir
    if (root / "index.html").is_file():
        return root
    return None


def build_site_url(
    repo_root: Path | str,
    *,
    projects_dir: Path,
    base_url: str = "",
    subpath: str = "",
) -> str | None:
    """Return the ``/site/<org>/<repo>/...`` URL if ``repo_root`` has a built site under ``projects_dir``."""
    root = Path(repo_root).expanduser().resolve()
    if resolve_site_root(root) is None:
        return None
    ws = projects_dir.expanduser().resolve()
    try:
        rel_parts = root.relative_to(ws).parts
    except ValueError:
        return None
    if len(rel_parts) != 2:
        return None
    org, repo = rel_parts
    clean_base = base_url.rstrip("/")
    clean_sub = subpath.lstrip("/")
    encoded_org = quote(org, safe="")
    encoded_repo = quote(repo, safe="")
    if clean_sub:
        encoded_sub = "/".join(quote(seg, safe="") for seg in clean_sub.split("/"))
        return f"{clean_base}/site/{encoded_org}/{encoded_repo}/{encoded_sub}"
    return f"{clean_base}/site/{encoded_org}/{encoded_repo}/"


def find_repo_icon(repo_root: Path | str, *, prefer_folio: bool = False) -> Path | None:
    """Locate the best PNG icon for a repository's standalone ``photon-app`` window."""
    root = Path(repo_root).expanduser().resolve()
    candidates: list[Path] = [
        root / "docsrc" / "_static" / "logo.png",
        root / "docsrc" / "_static" / "medallion.png",
        root / "static" / "logo.png",
    ]
    if prefer_folio:
        candidates.append(
            Path.home()
            / "PROJECTS"
            / "photon-platform"
            / "publish"
            / "src"
            / "photon_platform"
            / "publish"
            / "folio_review"
            / "static"
            / "logo.png"
        )
    candidates.append(Path(__file__).resolve().parent / "web" / "logo.png")
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def _find_tool(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    local_bin = Path.home() / ".local" / "bin" / name
    if local_bin.is_file() and os.access(local_bin, os.X_OK):
        return str(local_bin)
    return None


def _find_publish_python() -> Path | None:
    """Resolve the Python interpreter inside ``publish``'s managed ``uv tool`` environment."""
    candidates: list[Path] = [
        Path.home()
        / ".local"
        / "share"
        / "uv"
        / "tools"
        / "photon-platform-publish"
        / "bin"
        / "python",
    ]
    pub_bin = _find_tool("publish")
    if pub_bin:
        try:
            with Path(pub_bin).open("rb") as fh:
                first = fh.readline(256).decode("utf-8", errors="ignore").strip()
            if first.startswith("#!"):
                interp = first[2:].strip().split()[0]
                if interp and interp != "/usr/bin/env":
                    candidates.insert(0, Path(interp))
        except OSError:
            pass
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    return None


def open_url_in_browser(url: str, *, dry_run: bool = False) -> list[str] | None:
    """Open ``url`` in the user's preferred desktop web browser (detached)."""
    env_browser = os.environ.get("PUBLISH_BROWSER", "").strip()
    names = (env_browser, *_BROWSER_CANDIDATES) if env_browser else _BROWSER_CANDIDATES
    resolved: str | None = None
    for cand in names:
        if not cand:
            continue
        hit = shutil.which(cand)
        if hit:
            resolved = hit
            break
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            resolved = cand
            break
    if not resolved:
        return None
    cmd = [resolved, url]
    if not dry_run:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    return cmd


def _is_tcp_open(host: str, port: int, timeout: float = 0.12) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _is_port_free(port: int, host: str = "127.0.0.1") -> bool:
    if _is_tcp_open(host, port, timeout=0.06):
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError:
            return False
    return True


def _pick_free_port(
    preferred: int | None = None,
    *,
    start: int = _DEFAULT_FOLIO_PORT_START,
    end: int = _DEFAULT_FOLIO_PORT_END,
) -> int:
    if preferred is not None and _is_port_free(preferred):
        return preferred
    begin = preferred if (preferred is not None and preferred > start) else start
    for port in range(begin, end):
        if _is_port_free(port):
            return port
    for port in range(start, begin):
        if _is_port_free(port):
            return port
    msg = f"No open TCP port available in range {start}..{end - 1}"
    raise RuntimeError(msg)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    stat_path = Path(f"/proc/{pid}/stat")
    if stat_path.is_file():
        with contextlib.suppress(OSError):
            txt = stat_path.read_text(encoding="utf-8", errors="ignore")
            rparen = txt.rfind(")")
            if rparen != -1:
                state_tok = txt[rparen + 2 : rparen + 3]
                if state_tok == "Z":
                    return False
    return True


def _pid_looks_like_folio(pid: int) -> bool:
    cmdline_path = Path(f"/proc/{pid}/cmdline")
    if not cmdline_path.is_file():
        return True
    try:
        raw = cmdline_path.read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="ignore")
    except OSError:
        return True
    return any(tok in raw for tok in ("folio_review", "publish", "folio"))


def _sessions_file(cfg: ClerkConfig) -> Path:
    return cfg.state_dir / "folio_sessions.json"


def _load_sessions_unlocked(cfg: ClerkConfig) -> list[dict[str, Any]]:
    path = _sessions_file(cfg)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        raw_list = data.get("sessions", []) if isinstance(data, dict) else []
    except (OSError, json.JSONDecodeError):
        return []

    live: list[dict[str, Any]] = []
    dirty = False
    for entry in raw_list:
        if not isinstance(entry, dict):
            dirty = True
            continue
        pid = int(entry.get("pid", 0) or 0)
        port = int(entry.get("port", 0) or 0)
        if pid > 0 and port > 0 and _pid_alive(pid) and _is_tcp_open("127.0.0.1", port):
            live.append(entry)
        else:
            dirty = True

    if dirty:
        _save_sessions_unlocked(cfg, live)
    return live


def _save_sessions_unlocked(cfg: ClerkConfig, sessions: list[dict[str, Any]]) -> None:
    path = _sessions_file(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"sessions": sessions}, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def list_folio_sessions(config: ClerkConfig | None = None) -> list[dict[str, Any]]:
    """Return all currently live managed Folio Review server sessions."""
    cfg = config or load_config()
    with _SESSION_LOCK:
        return list(_load_sessions_unlocked(cfg))


def get_folio_session(
    repo_root: Path | str,
    config: ClerkConfig | None = None,
) -> dict[str, Any] | None:
    """Return the live Folio Review session for ``repo_root``, if any."""
    resolved = str(Path(repo_root).expanduser().resolve())
    for sess in list_folio_sessions(config):
        if sess.get("repo_root") == resolved:
            return sess
    return None


def _build_photon_app_cmd(
    *,
    app_id: str,
    title: str,
    url: str,
    icon: Path | None = None,
    new_window: bool = False,
) -> list[str]:
    app_bin = _find_tool("photon-app") or "photon-app"
    cmd = [
        app_bin,
        "--id",
        app_id,
        "--wm-class",
        app_id,
        "--title",
        title,
        "--url",
        url,
    ]
    if icon and icon.is_file():
        cmd.extend(["--icon", str(icon)])
    if new_window:
        cmd.append("--new")
    return cmd


def launch_site_viewer(
    repo_root: Path | str,
    *,
    target: str = "app",
    subpath: str = "",
    new_window: bool = False,
    config: ClerkConfig | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Open a repository's built website served via ``clerkd`` ``/site/<org>/<repo>/``."""
    cfg = config or load_config()
    root = Path(repo_root).expanduser().resolve()
    site_root = resolve_site_root(root)
    if site_root is None:
        return {
            "ok": False,
            "error": f"No built website found in {root.name} (docs/index.html missing). Run Build Docs first.",
            "repo_root": str(root),
        }

    base_url = f"http://{cfg.server_host}:{cfg.server_port}"
    rel_url = build_site_url(root, projects_dir=cfg.projects_dir, base_url="", subpath=subpath)
    full_url = build_site_url(root, projects_dir=cfg.projects_dir, base_url=base_url, subpath=subpath)
    if not full_url or not rel_url:
        return {
            "ok": False,
            "error": f"Repository {root} is outside projects_dir ({cfg.projects_dir}); cannot compute /site/ route.",
            "repo_root": str(root),
        }

    org_name = root.parent.name
    icon = find_repo_icon(root, prefer_folio=False)
    app_id = make_gtk_app_id("org.photon.Site", org_name, root.name)
    title = f"{root.name} — Site"

    if target == "url":
        return {
            "ok": True,
            "target": "url",
            "url": full_url,
            "rel_url": rel_url,
            "site_root": str(site_root),
            "repo_root": str(root),
            "dry_run": dry_run,
        }

    if target == "browser":
        cmd = open_url_in_browser(full_url, dry_run=dry_run)
        if not cmd:
            return {
                "ok": False,
                "error": "No desktop browser or xdg-open found on PATH",
                "url": full_url,
                "rel_url": rel_url,
            }
        return {
            "ok": True,
            "target": "browser",
            "url": full_url,
            "rel_url": rel_url,
            "site_root": str(site_root),
            "command": cmd,
            "dry_run": dry_run,
        }

    ui_cmd = _build_photon_app_cmd(
        app_id=app_id,
        title=title,
        url=full_url,
        icon=icon,
        new_window=new_window,
    )
    if not dry_run:
        subprocess.Popen(
            ui_cmd,
            cwd=root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    return {
        "ok": True,
        "target": "app",
        "app_id": app_id,
        "title": title,
        "url": full_url,
        "rel_url": rel_url,
        "site_root": str(site_root),
        "ui_command": ui_cmd,
        "dry_run": dry_run,
    }


def ensure_folio_server(
    repo_root: Path | str,
    *,
    preferred_port: int | None = None,
    config: ClerkConfig | None = None,
    dry_run: bool = False,
    wait_seconds: float = 8.0,
) -> dict[str, Any]:
    """Ensure a single tracked ``folio_review`` server is running for ``repo_root``."""
    cfg = config or load_config()
    root = Path(repo_root).expanduser().resolve()

    with _SESSION_LOCK:
        sessions = _load_sessions_unlocked(cfg)
        for existing in sessions:
            if existing.get("repo_root") == str(root):
                return {
                    "ok": True,
                    "reused": True,
                    "dry_run": dry_run,
                    "session": dict(existing),
                }

        pub_py = _find_publish_python()
        pub_bin = _find_tool("publish")
        try:
            port = _pick_free_port(preferred_port)
        except RuntimeError as exc:
            return {"ok": False, "error": str(exc), "repo_root": str(root)}

        if pub_py is not None:
            srv_cmd = [
                str(pub_py),
                "-m",
                "photon_platform.publish.folio_review.app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--root",
                str(root),
            ]
        elif pub_bin:
            srv_cmd = [
                pub_bin,
                "folio",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--root",
                str(root),
            ]
        else:
            return {
                "ok": False,
                "error": "publish tool not found on PATH or ~/.local/bin",
                "repo_root": str(root),
            }

        url = f"http://127.0.0.1:{port}"
        session_stub: dict[str, Any] = {
            "repo_root": str(root),
            "org": root.parent.name,
            "name": root.name,
            "pid": 0,
            "port": port,
            "url": url,
            "started_at": time.time(),
            "command": srv_cmd,
        }

        if dry_run:
            return {
                "ok": True,
                "reused": False,
                "dry_run": True,
                "session": session_stub,
                "server_command": srv_cmd,
            }

        log_dir = cfg.state_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"folio-{root.parent.name}-{root.name}.log"
        log_handle = log_path.open("wb")
        try:
            proc = subprocess.Popen(
                srv_cmd,
                cwd=root,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        finally:
            log_handle.close()

        deadline = time.monotonic() + wait_seconds
        ready = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            if _is_tcp_open("127.0.0.1", port, timeout=0.12):
                ready = True
                break
            time.sleep(0.1)

        if not ready:
            tail = ""
            with contextlib.suppress(OSError):
                tail = log_path.read_text(encoding="utf-8", errors="replace")[-1200:].strip()
            if proc.poll() is None:
                with contextlib.suppress(OSError):
                    os.killpg(proc.pid, signal.SIGTERM)
            return {
                "ok": False,
                "error": tail or f"Folio Review server failed to start on port {port}",
                "log_path": str(log_path),
                "server_command": srv_cmd,
            }

        session_stub["pid"] = proc.pid
        session_stub["log_path"] = str(log_path)
        sessions.append(session_stub)
        _save_sessions_unlocked(cfg, sessions)
        return {
            "ok": True,
            "reused": False,
            "dry_run": False,
            "session": dict(session_stub),
            "server_command": srv_cmd,
        }


def launch_folio_viewer(
    repo_root: Path | str,
    *,
    target: str = "app",
    port: int | None = None,
    new_window: bool = False,
    config: ClerkConfig | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Ensure Folio Review server is running for ``repo_root`` and open it in app/browser/url."""
    cfg = config or load_config()
    root = Path(repo_root).expanduser().resolve()
    srv = ensure_folio_server(root, preferred_port=port, config=cfg, dry_run=dry_run)
    if not srv.get("ok"):
        return srv

    session = srv["session"]
    url = str(session["url"])
    reused = bool(srv.get("reused", False))
    org_name = root.parent.name
    app_id = make_gtk_app_id("org.photon.Folio", org_name, root.name)
    title = f"Folio Review — {root.name}"
    icon = find_repo_icon(root, prefer_folio=True)

    result: dict[str, Any] = {
        "ok": True,
        "reused": reused,
        "target": target,
        "url": url,
        "port": session["port"],
        "pid": session["pid"],
        "session": session,
        "dry_run": dry_run,
    }
    if "server_command" in srv:
        result["server_command"] = srv["server_command"]

    if target in {"server", "url"}:
        return result

    if target == "browser":
        cmd = open_url_in_browser(url, dry_run=dry_run)
        if not cmd:
            return {
                **result,
                "ok": False,
                "error": "No desktop browser or xdg-open found on PATH",
            }
        result["browser_command"] = cmd
        return result

    ui_cmd = _build_photon_app_cmd(
        app_id=app_id,
        title=title,
        url=url,
        icon=icon,
        new_window=new_window,
    )
    result["app_id"] = app_id
    result["title"] = title
    result["ui_command"] = ui_cmd
    if not dry_run:
        subprocess.Popen(
            ui_cmd,
            cwd=root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    return result


def stop_folio_session(
    repo_root_or_port: Path | str | int,
    config: ClerkConfig | None = None,
) -> dict[str, Any]:
    """Terminate a tracked Folio Review server by repo path or port number."""
    cfg = config or load_config()
    target_port: int | None = None
    target_root: str | None = None
    if isinstance(repo_root_or_port, int):
        target_port = repo_root_or_port
    elif isinstance(repo_root_or_port, str) and repo_root_or_port.isdigit():
        target_port = int(repo_root_or_port)
    else:
        target_root = str(Path(repo_root_or_port).expanduser().resolve())

    with _SESSION_LOCK:
        sessions = _load_sessions_unlocked(cfg)
        matched: dict[str, Any] | None = None
        remaining: list[dict[str, Any]] = []
        for sess in sessions:
            is_match = (
                (target_port is not None and int(sess.get("port", 0)) == target_port)
                or (target_root is not None and sess.get("repo_root") == target_root)
            )
            if is_match and matched is None:
                matched = sess
            else:
                remaining.append(sess)

        if matched is None:
            return {"ok": False, "error": "No running Folio Review session matches target"}

        pid = int(matched.get("pid", 0) or 0)
        stopped = False
        if pid > 0 and _pid_alive(pid) and _pid_looks_like_folio(pid):
            try:
                os.killpg(pid, signal.SIGTERM)
            except OSError:
                with contextlib.suppress(OSError):
                    os.kill(pid, signal.SIGTERM)
            deadline = time.monotonic() + 2.5
            while time.monotonic() < deadline and _pid_alive(pid):
                time.sleep(0.08)
            if _pid_alive(pid):
                with contextlib.suppress(OSError):
                    os.killpg(pid, signal.SIGKILL)
            stopped = not _pid_alive(pid)
        else:
            stopped = True

        _save_sessions_unlocked(cfg, remaining)
        return {
            "ok": True,
            "stopped": stopped,
            "session": matched,
        }


_HTML_EXTS = frozenset({".html", ".htm"})
_SVG_EXTS = frozenset({".svg", ".svgz"})
_RASTER_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".tif", ".tiff"})
_VIDEO_EXTS = frozenset({".mp4", ".mkv", ".mov", ".webm", ".avi"})
_AUDIO_EXTS = frozenset({".wav", ".flac", ".ogg", ".mp3", ".m4a", ".opus", ".aup4", ".aup3"})
_DOC_VIEW_EXTS = frozenset({".pdf", ".djvu", ".epub"})
_CAD_EXTS = frozenset({".fcstd", ".step", ".stp", ".stl", ".obj"})

_OPTIONAL_GUI_TOOLS: dict[str, tuple[str, str]] = {
    "inkscape": ("Open in Inkscape", "Vector graphics editor"),
    "gimp": ("Open in GIMP", "Raster image editor"),
    "evince": ("Open in Evince", "Document viewer"),
    "freecad": ("Open in FreeCAD", "3D CAD modeler"),
    "audacity": ("Open in Audacity", "Audio editor"),
    "code": ("Open in VS Code", "Code editor"),
}


def _resolve_site_page_for_target(
    target: Path,
    repo_root: Path | None,
    cfg: ClerkConfig,
) -> tuple[Path, str, str] | None:
    """Resolve ``(repo_root, subpath, rel_url)`` if ``target`` maps to a served ``/site/`` page."""
    if repo_root is None:
        return None
    site_root = resolve_site_root(repo_root)
    if site_root is None:
        return None

    subpath = ""
    if target.is_file():
        ext = target.suffix.lower()
        if ext in _HTML_EXTS and target.is_relative_to(site_root):
            subpath = target.relative_to(site_root).as_posix()
        elif ext in {".rst", ".md"}:
            docsrc_dir = (repo_root / "docsrc").resolve()
            if docsrc_dir.is_dir() and target.is_relative_to(docsrc_dir):
                rel_html = target.relative_to(docsrc_dir).with_suffix(".html")
                if (site_root / rel_html).is_file():
                    subpath = rel_html.as_posix()
                else:
                    return None
            else:
                return None
        else:
            return None
    elif target.is_dir() and target.is_relative_to(site_root) and target != site_root:
        if (target / "index.html").is_file():
            subpath = target.relative_to(site_root).as_posix() + "/"

    rel_url = build_site_url(
        repo_root,
        projects_dir=cfg.projects_dir,
        base_url="",
        subpath=subpath,
    )
    if not rel_url:
        return None
    return repo_root, subpath, rel_url


def list_open_options(
    path: Path | str,
    *,
    config: ClerkConfig | None = None,
) -> list[dict[str, Any]]:
    """Build Ranger-style ranked ``Open With`` options for a file or directory."""
    cfg = config or load_config()
    target = Path(path).expanduser().resolve()
    ctx = determine_context(target)
    repo_root = ctx.project_root
    is_dir = target.is_dir()
    ext = target.suffix.lower() if not is_dir else ""

    options: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def _add(
        opt_id: str,
        label: str,
        *,
        category: str,
        detail: str = "",
        **extra: Any,
    ) -> None:
        if opt_id in seen_ids:
            return
        seen_ids.add(opt_id)
        options.append(
            {
                "id": opt_id,
                "label": label,
                "category": category,
                "detail": detail,
                **extra,
            }
        )

    site_match = _resolve_site_page_for_target(target, repo_root, cfg)

    if is_dir:
        if site_match is not None:
            _srepo, subpath, rel_url = site_match
            _add(
                "site_app",
                "Open Built Website (App Window)",
                category="web",
                detail=rel_url,
                subpath=subpath,
                rel_url=rel_url,
            )
            _add(
                "site_browser",
                "Open Built Website (Browser)",
                category="web",
                detail=rel_url,
                subpath=subpath,
                rel_url=rel_url,
            )
        if repo_root is not None and (
            "folio_scans" in ctx.capabilities or "folio_review" in ctx.capabilities
        ):
            _add(
                "folio_app",
                "Open Folio Review Viewer",
                category="codex",
                detail=f"publish folio — {repo_root.name}",
            )
        _add("terminal", "Open Terminal Here", category="shell", detail=cfg.terminal)
        _add("editor", f"Open Directory in {cfg.editor}", category="edit", detail=cfg.editor)
        _add("svxiv", "Browse Images in svxiv", category="media", detail="svxiv -t")
        _add("xdg_open", "Open in System File Manager", category="system", detail="xdg-open")
        return options

    # --- File-specific options ---
    if ext in _HTML_EXTS:
        if site_match is not None:
            _srepo, subpath, rel_url = site_match
            _add(
                "site_browser",
                "Open in Browser (clerkd HTTP)",
                category="web",
                detail=rel_url,
                subpath=subpath,
                rel_url=rel_url,
            )
            _add(
                "site_app",
                "Open in Site App Window (photon-app)",
                category="web",
                detail=rel_url,
                subpath=subpath,
                rel_url=rel_url,
            )
        else:
            _add("browser_file", "Open in Browser", category="web", detail=target.as_uri())
            _add("app_file", "Open in App Window (photon-app)", category="web", detail=target.name)
        _add("editor", f"Edit HTML in {cfg.editor}", category="edit", detail=f"{cfg.editor} {target.name}")
    elif ext in _SVG_EXTS:
        _add("svxiv", "Open in svxiv", category="media", detail="svxiv")
        _add("editor", f"Edit SVG Source in {cfg.editor}", category="edit", detail=f"{cfg.editor} {target.name}")
        if shutil.which("inkscape"):
            _add("tool:inkscape", "Open in Inkscape", category="media", detail="inkscape")
        _add("browser_file", "Open in Browser", category="web", detail=target.name)
    elif ext in _RASTER_EXTS:
        _add("svxiv", "Open in svxiv", category="media", detail="svxiv")
        if shutil.which("gimp"):
            _add("tool:gimp", "Open in GIMP", category="media", detail="gimp")
        _add("browser_file", "Open in Browser", category="web", detail=target.name)
    elif ext in _VIDEO_EXTS or ext in _AUDIO_EXTS:
        _add("mpv", "Play in mpv", category="media", detail="mpv --force-window=yes")
        if ext in _AUDIO_EXTS and shutil.which("audacity"):
            _add("tool:audacity", "Open in Audacity", category="media", detail="audacity")
    elif ext in _DOC_VIEW_EXTS:
        if shutil.which("evince"):
            _add("tool:evince", "Open in Evince", category="view", detail="evince")
        if ext == ".pdf":
            _add("browser_file", "Open PDF in Browser", category="web", detail=target.name)
    elif ext in _CAD_EXTS:
        if shutil.which("freecad"):
            _add("tool:freecad", "Open in FreeCAD", category="cad", detail="freecad")
    else:
        _add("editor", f"Edit in {cfg.editor}", category="edit", detail=f"{cfg.editor} {target.name}")
        if site_match is not None:
            _srepo, subpath, rel_url = site_match
            _add(
                "site_app",
                "Open Built HTML Page (App Window)",
                category="web",
                detail=rel_url,
                subpath=subpath,
                rel_url=rel_url,
            )
            _add(
                "site_browser",
                "Open Built HTML Page (Browser)",
                category="web",
                detail=rel_url,
                subpath=subpath,
                rel_url=rel_url,
            )

    # Include any custom openers from ~/.config/clerk/openers.toml matching this file
    builtin_names = {"svxiv", "mpv", "pdf", "cad", "audacity", "editor", "xdg-open"}
    for rule in load_openers(cfg):
        if rule.name in builtin_names:
            continue
        if rule.matches(target):
            _add(
                f"opener:{rule.name}",
                f"Open with {rule.name}",
                category="custom",
                detail=" ".join(rule.command),
            )

    # Always offer editor (if not already present), system default, and parent terminal
    if "editor" not in seen_ids and ext not in (_RASTER_EXTS | _VIDEO_EXTS | _AUDIO_EXTS | _DOC_VIEW_EXTS):
        _add("editor", f"Edit in {cfg.editor}", category="edit", detail=f"{cfg.editor} {target.name}")
    _add("xdg_open", "Open with System Default (xdg-open)", category="system", detail="xdg-open")
    _add("terminal", "Open Terminal in Parent Folder", category="shell", detail=cfg.terminal)

    return options


def execute_open_option(
    path: Path | str,
    *,
    option_id: str | None = None,
    custom_cmd: str | None = None,
    paths: list[str] | None = None,
    config: ClerkConfig | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute a chosen ``Open With`` option or custom command on ``path``."""
    cfg = config or load_config()
    target = Path(path).expanduser().resolve()
    if not target.exists():
        return {"ok": False, "error": f"Path not found: {path}"}

    work_dir = target if target.is_dir() else target.parent
    ctx = determine_context(target)
    repo_root = ctx.project_root

    def _spawn(cmd: list[str], mode_label: str) -> dict[str, Any]:
        if not dry_run:
            subprocess.Popen(
                cmd,
                cwd=work_dir,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        return {"ok": True, "mode": mode_label, "command": cmd, "dry_run": dry_run}

    if custom_cmd and custom_cmd.strip():
        try:
            tokens = shlex.split(custom_cmd.strip())
        except ValueError as exc:
            return {"ok": False, "error": f"Invalid command syntax: {exc}"}
        if not tokens:
            return {"ok": False, "error": "Empty command"}
        if any(tok in {"{}", "%s"} for tok in tokens):
            cmd = [str(target) if tok in {"{}", "%s"} else tok for tok in tokens]
        else:
            cmd = [*tokens, str(target)]
        return _spawn(cmd, tokens[0])

    opt = option_id or "default"

    if opt in {"site_app", "site_browser"}:
        site_match = _resolve_site_page_for_target(target, repo_root, cfg)
        if site_match is None:
            return {"ok": False, "error": "Target is not part of a built /site/ website"}
        srepo, subpath, _rel_url = site_match
        res = launch_site_viewer(
            srepo,
            target="app" if opt == "site_app" else "browser",
            subpath=subpath,
            config=cfg,
            dry_run=dry_run,
        )
        return {**res, "mode": opt}

    if opt == "folio_app":
        if repo_root is None:
            return {"ok": False, "error": "Not inside a repository"}
        res = launch_folio_viewer(repo_root, target="app", config=cfg, dry_run=dry_run)
        return {**res, "mode": opt}

    if opt == "browser_file":
        uri = target.as_uri()
        cmd = open_url_in_browser(uri, dry_run=dry_run)
        if not cmd:
            return {"ok": False, "error": "No desktop browser or xdg-open found on PATH"}
        return {"ok": True, "mode": "browser", "url": uri, "command": cmd, "dry_run": dry_run}

    if opt == "app_file":
        uri = target.as_uri()
        icon = find_repo_icon(repo_root or work_dir)
        app_id = make_gtk_app_id("org.photon.File", work_dir.name, target.stem)
        cmd = _build_photon_app_cmd(app_id=app_id, title=target.name, url=uri, icon=icon)
        return _spawn(cmd, "photon-app")

    if opt == "terminal":
        term = shutil.which(cfg.terminal) or shutil.which("gnome-terminal") or shutil.which("xterm")
        if not term:
            return {"ok": False, "error": "No terminal emulator found on PATH"}
        cmd = [term, "--working-directory", str(work_dir)] if "gnome-terminal" in term else [term]
        return _spawn(cmd, "terminal")

    if opt == "editor":
        term = shutil.which(cfg.terminal) or shutil.which("gnome-terminal") or shutil.which("xterm")
        if not term:
            return {"ok": False, "error": "No terminal emulator found for editor launch"}
        cmd = [term, "--working-directory", str(work_dir), "--", cfg.editor, str(target)]
        return _spawn(cmd, cfg.editor)

    if opt == "svxiv":
        svxiv = _find_tool("svxiv") or "svxiv"
        targets = [str(Path(p).expanduser().resolve()) for p in (paths or [str(target)])]
        cmd = [svxiv, "-t", *targets] if target.is_dir() else [svxiv, *targets]
        return _spawn(cmd, "svxiv")

    if opt == "mpv":
        mpv = shutil.which("mpv") or "mpv"
        targets = [str(Path(p).expanduser().resolve()) for p in (paths or [str(target)])]
        cmd = [mpv, "--force-window=yes", "--player-operation-mode=pseudo-gui", "--", *targets]
        return _spawn(cmd, "mpv")

    if opt == "xdg_open":
        opener = shutil.which("xdg-open") or "xdg-open"
        return _spawn([opener, str(target)], "xdg-open")

    if opt.startswith("tool:"):
        tool_name = opt.split(":", 1)[1]
        tool_bin = shutil.which(tool_name)
        if not tool_bin:
            return {"ok": False, "error": f"Program not found on PATH: {tool_name}"}
        return _spawn([tool_bin, str(target)], tool_name)

    if opt.startswith("opener:"):
        rule_name = opt.split(":", 1)[1]
        rule = next((r for r in load_openers(cfg) if r.name == rule_name), None)
        if rule is None:
            return {"ok": False, "error": f"Unknown opener rule: {rule_name}"}
        if rule.terminal:
            term = shutil.which(cfg.terminal) or shutil.which("gnome-terminal")
            cmd = (
                [term, "--working-directory", str(work_dir), "--", *rule.command, str(target)]
                if term
                else [*rule.command, str(target)]
            )
        else:
            cmd = [*rule.command, str(target)]
        return _spawn(cmd, rule.name)

    # Fallback: default resolved opener
    rule = resolve_opener(target, cfg)
    if rule.terminal:
        term = shutil.which(cfg.terminal) or shutil.which("gnome-terminal")
        cmd = (
            [term, "--working-directory", str(work_dir), "--", *rule.command, str(target)]
            if term
            else [*rule.command, str(target)]
        )
    else:
        cmd = [*rule.command, str(target)]
    return _spawn(cmd, rule.name)

