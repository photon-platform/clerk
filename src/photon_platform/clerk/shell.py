"""Reusable GTK3 + WebKit2GTK 2.50 single-instance & multi-window Desktop App Shell.

Provides ``photon-app`` and ``clerk ui``:

- Dedicated Alt-Tab icon, ``WM_CLASS``, and Pop!_OS global-hotkey raise/focus
  via ``Gtk.Application(application_id=...)``.
- ``--new`` (or ``Ctrl+Shift+N`` inside the window) spawns an independent
  side-by-side native window inside the same process.
- Works with ``clerkd`` (FastAPI) AND any existing Flask app (``phi-WORKS``,
  ``dots-and-prayers``, ``publish folio``, ``geometor/explorer``).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

from .config import load_config
from .service import default_applications_dir
from .viewer.app import load_gtk_webkit

__all__ = [
    "build_clerk_url",
    "ensure_desktop_launcher",
    "ensure_local_service_ready",
    "is_port_open",
    "launch_app_shell",
    "main",
    "parse_shell_args",
]


def is_port_open(host: str, port: int, timeout: float = 0.2) -> bool:
    """Return whether a localhost TCP port is accepting connections."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _start_embedded_clerkd(host: str, port: int) -> None:
    """Fallback in-process uvicorn thread when ``clerkd`` is not yet a systemd service."""
    import uvicorn

    from .server.app import create_app

    app = create_app()
    config = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="clerkd-embedded", daemon=True)
    thread.start()


def ensure_local_service_ready(
    url: str,
    *,
    service_id: str | None = None,
    wait_seconds: float = 5.0,
) -> bool:
    """Ensure the localhost backend for ``url`` is reachable, starting it if needed.

    1. Returns immediately if the TCP port is already open.
    2. If ``service_id`` is given, tries ``systemctl --user start <service_id>.service``.
    3. For ``clerkd`` when systemd hasn't been installed yet, falls back to an
       embedded background Uvicorn thread so ``clerk ui`` works zero-config.
    """
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if is_port_open(host, port):
        return True

    started_via_systemd = False
    if service_id:
        proc = subprocess.run(
            ["systemctl", "--user", "start", f"{service_id}.service"],
            capture_output=True,
            text=True,
            check=False,
        )
        started_via_systemd = proc.returncode == 0

    if not started_via_systemd and service_id == "clerkd":
        try:
            _start_embedded_clerkd(host, port)
        except ImportError:
            return False

    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if is_port_open(host, port, timeout=0.15):
            return True
        time.sleep(0.08)
    return is_port_open(host, port, timeout=0.2)


def build_clerk_url(
    base_url: str,
    *,
    path: Path | str | None = None,
    slot: str | None = None,
) -> str:
    """Compose a Clerk Web UI URL with optional initial path or focus slot hash."""
    clean_base = base_url.rstrip("/")
    if slot:
        return f"{clean_base}/#focus={quote(slot)}"
    if path is not None:
        resolved = str(Path(path).expanduser().resolve())
        return f"{clean_base}/#path={quote(resolved)}"
    return f"{clean_base}/"


def _load_window_icon_pixbufs(icon_path: str) -> list[Any]:
    """Load multi-resolution ``GdkPixbuf`` icons for crisp Alt-Tab and panel rendering."""
    try:
        from gi.repository import GdkPixbuf
    except ImportError:
        return []
    pixbufs: list[Any] = []
    for size in (16, 32, 48, 64, 128, 256):
        with contextlib.suppress(Exception):
            pixbufs.append(GdkPixbuf.Pixbuf.new_from_file_at_scale(icon_path, size, size, True))
    return pixbufs


def ensure_desktop_launcher(
    *,
    app_id: str,
    title: str,
    url: str,
    wm_class: str,
    icon_path: str | None = None,
    service_id: str | None = None,
    applications_dir: Path | None = None,
) -> Path | None:
    """Ensure ``<app_id>.desktop`` exists so GNOME / Pop!_OS Alt-Tab resolves the app icon.

    GNOME Shell matches GTK windows by ``_GTK_APPLICATION_ID`` (``<app_id>.desktop``)
    and ``StartupWMClass``. Auto-provisioning this lightweight XDG entry guarantees a
    real Alt-Tab & Dock icon even before ``clerk service install`` is run.
    """
    a_dir = applications_dir or default_applications_dir()
    desktop_path = a_dir / f"{app_id}.desktop"
    app_bin = shutil.which("photon-app") or str(Path.home() / ".local" / "bin" / "photon-app")
    icon = icon_path or "utilities-terminal"

    cmd = [
        app_bin,
        "--id",
        app_id,
        "--wm-class",
        wm_class,
        "--title",
        title,
        "--url",
        url.split("#", 1)[0],
        "--icon",
        icon,
    ]
    if service_id:
        cmd.extend(["--service", service_id])

    content = "\n".join(
        [
            "[Desktop Entry]",
            "Type=Application",
            "Version=1.0",
            f"Name={title}",
            f"Comment=PHOTON Desktop-Web App ({url.split('#', 1)[0]})",
            f"Exec={shlex.join(cmd)}",
            f"Icon={icon}",
            "Terminal=false",
            "Categories=Development;Utility;",
            f"StartupWMClass={wm_class}",
            "StartupNotify=true",
            "",
        ]
    )
    try:
        a_dir.mkdir(parents=True, exist_ok=True)
        existing = desktop_path.read_text(encoding="utf-8") if desktop_path.is_file() else ""
        if existing != content:
            desktop_path.write_text(content, encoding="utf-8")
            if service_id:
                legacy = a_dir / f"photon-{service_id}.desktop"
                if legacy != desktop_path and legacy.exists():
                    legacy.unlink()
            if updater := shutil.which("update-desktop-database"):
                subprocess.run(
                    [updater, str(a_dir)],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
        return desktop_path
    except OSError:
        return None


def launch_app_shell(
    *,
    url: str,
    app_id: str = "org.photon.Clerk",
    title: str = "PHOTON Clerk",
    icon_path: str | None = None,
    wm_class: str | None = None,
    width: int = 1480,
    height: int = 920,
    new_window: bool = False,
    service_id: str | None = None,
) -> int:
    """Launch (or raise/focus) a native GTK3 + WebKit2GTK 2.50 chromeless app window.

    Args:
        url: Localhost URL to render.
        app_id: Reverse-DNS GTK application ID for single-instance focus raising.
        title: Native window title.
        icon_path: Optional SVG/PNG icon file path for Alt-Tab and launcher.
        wm_class: Optional X11 ``WM_CLASS`` string.
        width: Initial window width in pixels.
        height: Initial window height in pixels.
        new_window: Force opening a new independent window even if one exists.
        service_id: Optional ``systemd --user`` service ID to auto-start if offline.

    Returns:
        GTK application exit status code.
    """
    if service_id:
        ensure_local_service_ready(url, service_id=service_id)

    slug = wm_class or app_id
    if icon_path and Path(icon_path).is_file():
        ensure_desktop_launcher(
            app_id=app_id,
            title=title,
            url=url,
            wm_class=slug,
            icon_path=icon_path,
            service_id=service_id,
        )

    Gtk, Gdk, WebKit2, GLib, Gio, _Soup = load_gtk_webkit()
    gtk_settings = Gtk.Settings.get_default()
    if gtk_settings is not None:
        with contextlib.suppress(Exception):
            gtk_settings.set_property("gtk-application-prefer-dark-theme", True)

    GLib.set_prgname(slug)
    GLib.set_application_name(title)

    icon_pixbufs: list[Any] = []
    if icon_path and Path(icon_path).is_file():
        icon_pixbufs = _load_window_icon_pixbufs(icon_path)
        if icon_pixbufs:
            with contextlib.suppress(Exception):
                Gtk.Window.set_default_icon_list(icon_pixbufs)
        else:
            with contextlib.suppress(Exception):
                Gtk.Window.set_default_icon_from_file(icon_path)

    app = Gtk.Application(
        application_id=app_id,
        flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
    )

    def _spawn_window(target_url: str) -> Any:
        win = Gtk.ApplicationWindow(application=app, title=title)
        win.set_default_size(width, height)
        win.set_wmclass(slug, slug)
        if icon_pixbufs:
            with contextlib.suppress(Exception):
                win.set_icon_list(icon_pixbufs)
        elif icon_path and Path(icon_path).is_file():
            with contextlib.suppress(Exception):
                win.set_icon_from_file(icon_path)

        ucm = WebKit2.UserContentManager()
        ucm.register_script_message_handler("photonApp")

        webview = WebKit2.WebView.new_with_user_content_manager(ucm)
        settings = webview.get_settings()
        settings.set_enable_developer_extras(True)
        settings.set_enable_smooth_scrolling(False)

        is_fullscreen = {"value": False}

        def _toggle_fullscreen() -> None:
            if is_fullscreen["value"]:
                win.unfullscreen()
                is_fullscreen["value"] = False
            else:
                win.fullscreen()
                is_fullscreen["value"] = True

        def _trigger_print() -> None:
            op = WebKit2.PrintOperation.new(webview)
            op.run_dialog(win)

        def _on_print(_wv: Any, print_op: Any) -> bool:
            print_op.run_dialog(win)
            return True

        def _on_create(_wv: Any, navigation_action: Any) -> Any:
            req = navigation_action.get_request() if navigation_action else None
            uri = req.get_uri() if req else ""
            if not uri:
                return None
            parsed_uri = urlparse(uri)
            if parsed_uri.hostname in {"127.0.0.1", "localhost", "::1"}:
                _spawn_window(uri)
            elif parsed_uri.scheme in {"http", "https"}:
                with contextlib.suppress(Exception):
                    Gio.AppInfo.launch_default_for_uri(uri, None)
            return None

        def _on_window_state(_w: Any, event: Any) -> bool:
            is_fullscreen["value"] = bool(
                event.new_window_state & Gdk.WindowState.FULLSCREEN
            )
            return False

        def _on_key_press(_w: Any, event: Any) -> bool:
            mods = event.state & (
                Gdk.ModifierType.CONTROL_MASK
                | Gdk.ModifierType.SHIFT_MASK
                | Gdk.ModifierType.MOD1_MASK
            )
            ctrl = bool(mods & Gdk.ModifierType.CONTROL_MASK)
            shift = bool(mods & Gdk.ModifierType.SHIFT_MASK)
            alt = bool(mods & Gdk.ModifierType.MOD1_MASK)
            key = event.keyval

            if key == Gdk.KEY_F11:
                _toggle_fullscreen()
                return True
            if (
                ctrl
                and not alt
                and key in (Gdk.KEY_p, Gdk.KEY_P)
                and (shift or app_id != "org.photon.Clerk")
            ):
                _trigger_print()
                return True
            if (
                alt
                and not ctrl
                and app_id != "org.photon.Clerk"
                and key == Gdk.KEY_Left
                and webview.can_go_back()
            ):
                webview.go_back()
                return True
            if (
                alt
                and not ctrl
                and app_id != "org.photon.Clerk"
                and key == Gdk.KEY_Right
                and webview.can_go_forward()
            ):
                webview.go_forward()
                return True
            if not ctrl and not alt and key == Gdk.KEY_F5:
                webview.reload_bypass_cache()
                return True
            if ctrl and shift and not alt and key in (Gdk.KEY_r, Gdk.KEY_R):
                webview.reload_bypass_cache()
                return True
            if ctrl and not alt and key in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
                webview.set_zoom_level(min(3.0, webview.get_zoom_level() + 0.1))
                return True
            if ctrl and not alt and key in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
                webview.set_zoom_level(max(0.4, webview.get_zoom_level() - 0.1))
                return True
            if ctrl and not alt and key in (Gdk.KEY_0, Gdk.KEY_KP_0):
                webview.set_zoom_level(1.0)
                return True
            return False

        def _on_js_msg(_manager: Any, js_res: Any) -> None:
            try:
                raw = js_res.get_js_value().to_json(0)
                msg = json.loads(raw) if raw else {}
            except Exception:  # noqa: BLE001
                return
            action = msg.get("action")
            if action == "new_window":
                _spawn_window(str(msg.get("url") or url))
            elif action == "title" and msg.get("title"):
                win.set_title(str(msg["title"]))
            elif action == "fullscreen":
                _toggle_fullscreen()
            elif action == "print":
                _trigger_print()
            elif action == "close_window":
                win.destroy()

        win.connect("window-state-event", _on_window_state)
        win.connect("key-press-event", _on_key_press)
        webview.connect("print", _on_print)
        webview.connect("create", _on_create)
        ucm.connect("script-message-received::photonApp", _on_js_msg)
        webview.load_uri(target_url)
        win.add(webview)
        win.show_all()
        win.present()
        win._clerk_webview = webview  # type: ignore[attr-defined]
        return win

    def _on_command_line(_app: Any, cmdline: Any) -> int:
        argv = list(cmdline.get_arguments()[1:])
        wants_new = "--new" in argv or new_window
        target_url = url
        for idx, tok in enumerate(argv):
            if tok == "--url" and idx + 1 < len(argv):
                target_url = argv[idx + 1]
                break

        windows = app.get_windows()
        if windows and not wants_new:
            primary = windows[0]
            if target_url and target_url != url and hasattr(primary, "_clerk_webview"):
                primary._clerk_webview.load_uri(target_url)
            primary.present()
        else:
            _spawn_window(target_url)
        return 0

    app.connect("command-line", _on_command_line)
    # Forward normalized args so remote primary instance receives --new / --url cleanly
    gtk_argv = [slug, "--url", url]
    if new_window:
        gtk_argv.append("--new")
    return int(app.run(gtk_argv))


def parse_shell_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse ``photon-app`` CLI arguments."""
    cfg = load_config()
    default_url = f"http://{cfg.server_host}:{cfg.server_port}/"
    parser = argparse.ArgumentParser(
        prog="photon-app",
        description="Reusable GTK3 + WebKit2GTK 2.50 single-instance & multi-window desktop shell.",
    )
    parser.add_argument("--url", default=default_url, help="Localhost app URL to open.")
    parser.add_argument("--id", dest="app_id", default="org.photon.Clerk", help="GTK application ID.")
    parser.add_argument("--title", default="PHOTON Clerk", help="Native window title.")
    parser.add_argument("--icon", default=None, help="Path to PNG/SVG window icon.")
    parser.add_argument("--wm-class", default=None, help="Custom X11 WM_CLASS.")
    parser.add_argument("--service", default=None, help="systemd --user service ID to auto-start.")
    parser.add_argument("--width", type=int, default=1480, help="Initial window width.")
    parser.add_argument("--height", type=int, default=920, help="Initial window height.")
    parser.add_argument(
        "--new",
        action="store_true",
        help="Open a new independent window instead of raising an existing one.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Entry point for ``photon-app``."""
    args = parse_shell_args(argv)
    rc = launch_app_shell(
        url=args.url,
        app_id=args.app_id,
        title=args.title,
        icon_path=args.icon,
        wm_class=args.wm_class,
        width=args.width,
        height=args.height,
        new_window=args.new,
        service_id=args.service,
    )
    sys.exit(rc)


if __name__ == "__main__":
    main()
