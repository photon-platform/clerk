"""Built-in static website serving helpers and managed Folio Review session lifecycle."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .config import ClerkConfig, load_config

__all__ = [
    "build_site_url",
    "ensure_folio_server",
    "find_repo_icon",
    "get_folio_session",
    "launch_folio_viewer",
    "launch_site_viewer",
    "list_folio_sessions",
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
