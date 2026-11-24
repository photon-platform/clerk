"""GTK3 + WebKit2GTK 2.50 native viewer host and zero-copy ``svxiv://`` router."""

from __future__ import annotations

import contextlib
import json
import mimetypes
import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .actions import run_key_handler, write_focus_pins
from .daemon import DaemonSocketListener
from .files import build_items_from_paths
from .models import PROFILES, THEMES, MediaItem, ViewerConfig
from .styles import BASE_SHADOW_CSS, StyleEngine, get_theme_css
from .svg_utils import extract_svg_metadata, prepare_svg_markup, read_svg_text

STATIC_DIR: Path = Path(__file__).resolve().parent / "static"

_ASSET_MIME_OVERRIDES: dict[str, str] = {
    ".svg": "image/svg+xml; charset=utf-8",
    ".svgz": "image/svg+xml; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".avif": "image/avif",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
}


class ViewerDependencyError(RuntimeError):
    """Raised when GTK3 or WebKit2GTK 4.0 bindings are unavailable."""


def load_gtk_webkit() -> tuple[Any, Any, Any, Any, Any, Any]:
    """Import and return ``(Gtk, Gdk, WebKit2, GLib, Gio, Soup)`` lazily.

    Raises:
        ViewerDependencyError: With actionable installation guidance when
            ``PyGObject`` or ``WebKit2-4.0`` typelibs are missing.
    """
    try:
        import gi
    except ImportError as exc:
        raise ViewerDependencyError(
            "PyGObject (gi) is required to run svxiv. Install the optional extra with:\n"
            "  uv pip install 'PyGObject<3.52'\n"
            "or install clerk with viewer support:\n"
            "  uv tool install --editable '/home/phi/PROJECTS/photon-platform/clerk[viewer]'"
        ) from exc

    try:
        gi.require_version("Gdk", "3.0")
        gi.require_version("Gtk", "3.0")
        gi.require_version("WebKit2", "4.0")
        from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2
    except (ImportError, ValueError) as exc:
        raise ViewerDependencyError(
            f"GTK 3.0 and WebKit2GTK 4.0 typelibs are required for svxiv: {exc}\n"
            "On Ubuntu/Debian install: gir1.2-gtk-3.0 gir1.2-webkit2-4.0"
        ) from exc

    soup: Any = None
    try:
        gi.require_version("Soup", "2.4")
        from gi.repository import Soup

        soup = Soup
    except (ImportError, ValueError):
        soup = None

    return Gtk, Gdk, WebKit2, GLib, Gio, soup


def guess_mime_type(path: Path) -> str:
    """Return an accurate HTTP Content-Type for a local media or static file."""
    ext = path.suffix.lower()
    if ext in _ASSET_MIME_OVERRIDES:
        return _ASSET_MIME_OVERRIDES[ext]
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


class ViewerSession:
    """Pure-Python state & ``svxiv://`` URI router backing a single viewer window.

    Separating URI resolution from GTK widgets allows thorough headless unit
    testing of ``svxiv://`` endpoints, CSS profiles, and asset resolution.
    """

    def __init__(
        self,
        items: list[MediaItem],
        config: ViewerConfig,
        *,
        session_id: str | None = None,
        render_mode: bool = False,
    ) -> None:
        """Create a viewer session bound to an indexed list of media items."""
        self.session_id = session_id or uuid.uuid4().hex[:10]
        self.items = items
        self.config = config
        self.render_mode = render_mode
        self.style_engine = StyleEngine(config.css_files)
        self.marked_paths: list[str] = []
        self._item_repo_ids: dict[int, str | None] = {}
        for item in items:
            self._item_repo_ids[item.index] = self.style_engine.register_repo_css(item.repo_css)

    def build_list_payload(self) -> dict[str, Any]:
        """Build the initial JSON bootstrap payload served at ``svxiv://list/<sid>``."""
        start_idx = max(0, min(len(self.items) - 1, self.config.start_index - 1))
        return {
            "session": self.session_id,
            "renderMode": self.render_mode,
            "config": {
                "thumbnailMode": self.config.thumbnail_mode,
                "outputMarked": self.config.output_marked,
                "hideBar": self.config.hide_bar or self.render_mode,
                "fullscreen": self.config.fullscreen,
                "startIndex": start_idx,
                "theme": self.config.normalized_theme(),
                "profile": self.config.normalized_profile(),
                "heavySvgBytes": max(1, self.config.heavy_svg_kb) * 1024,
                "title": self.config.title,
                "hasUserCss": bool(self.config.css_files),
            },
            "themes": list(THEMES),
            "profiles": list(PROFILES),
            "items": [
                item.to_dict(repo_css_id=self._item_repo_ids.get(item.index))
                for item in self.items
            ],
        }

    def get_item(self, idx: int) -> MediaItem | None:
        """Return the :class:`MediaItem` at zero-based index ``idx``, if valid."""
        if 0 <= idx < len(self.items):
            return self.items[idx]
        return None

    def resolve_asset_path(self, item: MediaItem, relpath: str) -> Path | None:
        """Safely resolve a relative sibling asset path against ``item.path.parent``."""
        decoded = unquote(relpath).lstrip("/")
        if not decoded or "\x00" in decoded:
            return None
        candidate = (item.path.parent / decoded).resolve()
        if candidate.is_file():
            return candidate
        parts = item.path.parent.parts
        if "docsrc" in parts:
            idx = len(parts) - 1 - parts[::-1].index("docsrc")
            mirror = (Path(*parts[:idx], "resources", *parts[idx + 1 :]) / decoded).resolve()
            if mirror.is_file():
                return mirror
        return None

    def handle_uri(self, uri: str) -> tuple[int, str, bytes]:
        """Resolve a ``svxiv://`` URI into ``(http_status, content_type, body)``.

        Supported routes (both session-scoped and default-session shorthand):
        - ``svxiv://app/<sid>/<file>`` or ``svxiv://app/<file>``
        - ``svxiv://list/<sid>`` or ``svxiv://list``
        - ``svxiv://svg/<sid>/<idx>``
        - ``svxiv://item/<sid>/<idx>``
        - ``svxiv://asset/<sid>/<idx>/<relpath>``
        - ``svxiv://css/<sid>/<kind>[/<arg>]``
        """
        parsed = urlparse(uri)
        host = parsed.netloc.lower()
        parts = [p for p in parsed.path.split("/") if p]

        # Strip session ID prefix if present as first path component
        if parts and parts[0] == self.session_id:
            parts = parts[1:]

        if host == "app":
            return self._serve_static(parts)
        if host == "list":
            payload = json.dumps(self.build_list_payload(), separators=(",", ":")).encode("utf-8")
            return 200, "application/json; charset=utf-8", payload
        if host == "svg":
            return self._serve_svg_json(parts)
        if host == "item":
            return self._serve_item_bytes(parts)
        if host == "asset":
            return self._serve_asset_bytes(parts)
        if host == "css":
            return self._serve_css(parts)
        return 404, "text/plain; charset=utf-8", f"Unknown svxiv route: {uri}".encode()

    def _serve_static(self, parts: list[str]) -> tuple[int, str, bytes]:
        filename = parts[0] if parts else "index.html"
        if "/" in filename or "\\" in filename or filename in (".", ".."):
            return 403, "text/plain; charset=utf-8", b"Forbidden"
        target = (STATIC_DIR / filename).resolve()
        if target.parent != STATIC_DIR.resolve() or not target.is_file():
            return 404, "text/plain; charset=utf-8", f"Static asset not found: {filename}".encode()
        return 200, guess_mime_type(target), target.read_bytes()

    def _serve_svg_json(self, parts: list[str]) -> tuple[int, str, bytes]:
        if not parts or not parts[0].isdigit():
            return 400, "text/plain; charset=utf-8", b"Missing item index"
        idx = int(parts[0])
        item = self.get_item(idx)
        if item is None or item.kind != "svg":
            return 404, "text/plain; charset=utf-8", b"SVG item not found"
        try:
            raw_svg = read_svg_text(item.path)
        except OSError as exc:
            return 500, "text/plain; charset=utf-8", str(exc).encode("utf-8")

        meta = extract_svg_metadata(raw_svg, item.path)
        prepared = prepare_svg_markup(raw_svg, idx, session_id=self.session_id)

        paired_url: str | None = None
        if meta["pairedHref"]:
            paired_url = f"svxiv://asset/{self.session_id}/{idx}/{meta['pairedHref'].lstrip('./')}"
        elif item.paired_raster is not None:
            paired_url = f"svxiv://asset/{self.session_id}/{idx}/{item.paired_raster.name}"

        payload = {
            "i": idx,
            "name": item.path.name,
            "path": str(item.path),
            "size": item.size_bytes,
            "markup": prepared,
            "profile": meta["profile"],
            "meta": meta,
            "pairedUrl": paired_url,
            "repoCssId": self._item_repo_ids.get(idx),
        }
        return (
            200,
            "application/json; charset=utf-8",
            json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        )

    def _serve_item_bytes(self, parts: list[str]) -> tuple[int, str, bytes]:
        if not parts or not parts[0].isdigit():
            return 400, "text/plain; charset=utf-8", b"Missing item index"
        item = self.get_item(int(parts[0]))
        if item is None or not item.path.is_file():
            return 404, "text/plain; charset=utf-8", b"Item not found"
        try:
            data = item.path.read_bytes()
        except OSError as exc:
            return 500, "text/plain; charset=utf-8", str(exc).encode("utf-8")
        return 200, guess_mime_type(item.path), data

    def _serve_asset_bytes(self, parts: list[str]) -> tuple[int, str, bytes]:
        if len(parts) < 2 or not parts[0].isdigit():
            return 400, "text/plain; charset=utf-8", b"Invalid asset URI"
        item = self.get_item(int(parts[0]))
        if item is None:
            return 404, "text/plain; charset=utf-8", b"Parent item not found"
        relpath = "/".join(parts[1:])
        asset_path = self.resolve_asset_path(item, relpath)
        if asset_path is None:
            return 404, "text/plain; charset=utf-8", f"Asset not found: {relpath}".encode()
        try:
            data = asset_path.read_bytes()
        except OSError as exc:
            return 500, "text/plain; charset=utf-8", str(exc).encode("utf-8")
        return 200, guess_mime_type(asset_path), data

    def _serve_css(self, parts: list[str]) -> tuple[int, str, bytes]:
        if not parts:
            return 400, "text/plain; charset=utf-8", b"Missing CSS target"
        key = parts[0]
        if key == "base":
            css = BASE_SHADOW_CSS
        elif key == "theme" and len(parts) >= 2:
            css = get_theme_css(parts[1])
        elif key == "profile" and len(parts) >= 2:
            css = self.style_engine.get_profile_css(parts[1])
        elif key in PROFILES:
            css = self.style_engine.get_profile_css(key)
        elif key == "user":
            css = self.style_engine.get_user_css()
        elif key == "repo" and len(parts) >= 2:
            css = self.style_engine.get_repo_css(parts[1])
        else:
            return 404, "text/plain; charset=utf-8", f"Unknown CSS channel: {'/'.join(parts)}".encode()
        return 200, "text/css; charset=utf-8", css.encode("utf-8")


class SvxivSchemeHub:
    """Process-wide registry multiplexing ``svxiv://`` requests across sessions."""

    def __init__(self) -> None:
        self._sessions: dict[str, ViewerSession] = {}
        self._default_session_id: str | None = None
        self._registered = False

    def register_session(self, session: ViewerSession) -> None:
        """Register an active :class:`ViewerSession` for ``svxiv://`` routing."""
        self._sessions[session.session_id] = session
        self._default_session_id = session.session_id

    def unregister_session(self, session_id: str) -> None:
        """Unregister a closed session."""
        self._sessions.pop(session_id, None)
        if self._default_session_id == session_id:
            self._default_session_id = next(iter(self._sessions), None)

    def ensure_webkit_scheme(self, context: Any, web_kit2: Any, gio: Any, glib: Any, soup: Any) -> None:
        """Register the custom ``svxiv://`` scheme once on ``WebKit2.WebContext``."""
        if self._registered:
            return
        security = context.get_security_manager()
        security.register_uri_scheme_as_secure("svxiv")
        security.register_uri_scheme_as_cors_enabled("svxiv")
        context.register_uri_scheme(
            "svxiv",
            lambda req: self._dispatch_request(req, web_kit2, gio, glib, soup),
        )
        self._registered = True

    def resolve_session_for_uri(self, uri: str) -> ViewerSession | None:
        """Select the :class:`ViewerSession` addressed by ``uri``."""
        parsed = urlparse(uri)
        parts = [p for p in parsed.path.split("/") if p]
        if parts and parts[0] in self._sessions:
            return self._sessions[parts[0]]
        if self._default_session_id:
            return self._sessions.get(self._default_session_id)
        return None

    def _dispatch_request(
        self,
        request: Any,
        web_kit2: Any,
        gio: Any,
        glib: Any,
        soup: Any,
    ) -> None:
        uri = request.get_uri()
        session = self.resolve_session_for_uri(uri)
        if session is None:
            status, mime, data = 404, "text/plain; charset=utf-8", b"No active svxiv session"
        else:
            status, mime, data = session.handle_uri(uri)

        stream = gio.MemoryInputStream.new_from_bytes(glib.Bytes.new(data))
        if hasattr(request, "finish_with_response"):
            response = web_kit2.URISchemeResponse.new(stream, len(data))
            response.set_status(status, "OK" if status == 200 else "Error")
            response.set_content_type(mime)
            if soup is not None:
                headers = soup.MessageHeaders.new(soup.MessageHeadersType.RESPONSE)
                headers.append("Access-Control-Allow-Origin", "*")
                headers.append("Cache-Control", "no-store")
                response.set_http_headers(headers)
            request.finish_with_response(response)
        else:
            request.finish(stream, len(data), mime)


_SCHEME_HUB = SvxivSchemeHub()


def get_scheme_hub() -> SvxivSchemeHub:
    """Return the process-wide :class:`SvxivSchemeHub` singleton."""
    return _SCHEME_HUB


def eval_js(webview: Any, script: str) -> None:
    """Evaluate JavaScript on a WebKit2 WebView using the non-deprecated 2.50 API."""
    if hasattr(webview, "evaluate_javascript"):
        webview.evaluate_javascript(script, -1, None, None, None, None)
    else:
        webview.run_javascript(script, None, None)


class SvxivWindow:
    """Native GTK3 + WebKit2GTK window hosting one :class:`ViewerSession`."""

    def __init__(
        self,
        session: ViewerSession,
        *,
        on_closed: Callable[[list[str]], None] | None = None,
    ) -> None:
        """Create and wire the GTK3 window, WebView, JS bridge, and CSS watcher."""
        Gtk, Gdk, WebKit2, GLib, Gio, Soup = load_gtk_webkit()
        self._Gtk = Gtk
        self._GLib = GLib
        self._WebKit2 = WebKit2
        self.session = session
        self._on_closed = on_closed
        self._closed = False
        self._is_fullscreen = False
        self._watch_source_id: int | None = None

        context = WebKit2.WebContext.get_default()
        _SCHEME_HUB.ensure_webkit_scheme(context, WebKit2, Gio, GLib, Soup)
        _SCHEME_HUB.register_session(session)

        ucm = WebKit2.UserContentManager()
        ucm.register_script_message_handler("svxiv")
        ucm.connect("script-message-received::svxiv", self._on_js_message)

        self.webview = WebKit2.WebView.new_with_user_content_manager(ucm)
        settings = self.webview.get_settings()
        settings.set_enable_developer_extras(True)
        settings.set_enable_smooth_scrolling(False)
        settings.set_hardware_acceleration_policy(
            WebKit2.HardwareAccelerationPolicy.ON_DEMAND
        )

        # Match dark Codex backdrop immediately to avoid white flash before load
        bg = Gdk.RGBA()
        bg.parse("#1e1e20")
        self.webview.set_background_color(bg)

        self.window = Gtk.Window(title=session.config.title or "svxiv")
        self.window.set_role("svxiv")
        self.window.set_default_size(1280, 860)
        self.window.add(self.webview)
        self.window.connect("destroy", self._on_destroy)
        self.window.connect("window-state-event", self._on_window_state)

        if session.config.fullscreen:
            self.window.fullscreen()
            self._is_fullscreen = True

        self._watch_source_id = GLib.timeout_add(300, self._poll_css_updates)

    def show(self) -> None:
        """Present the window and load the viewer shell via ``svxiv://``."""
        self.window.show_all()
        self.webview.grab_focus()
        self.webview.load_uri(f"svxiv://app/{self.session.session_id}/index.html")

    def _on_window_state(self, _widget: Any, event: Any) -> bool:
        from gi.repository import Gdk

        self._is_fullscreen = bool(event.new_window_state & Gdk.WindowState.FULLSCREEN)
        return False

    def _poll_css_updates(self) -> bool:
        if self._closed:
            return False
        updates = self.session.style_engine.check_updates()
        if updates:
            payload = json.dumps(updates)
            eval_js(
                self.webview,
                f"window.__svxivPushCss && window.__svxivPushCss({payload});",
            )
        return True

    def _on_js_message(self, _manager: Any, js_result: Any) -> None:
        raw_json = js_result.get_js_value().to_json(0)
        try:
            msg = json.loads(raw_json)
        except json.JSONDecodeError:
            return
        if not isinstance(msg, dict):
            return

        action = msg.get("action")
        if action == "marks":
            marked = msg.get("marked")
            if isinstance(marked, list):
                self.session.marked_paths = [str(p) for p in marked]
        elif action == "quit":
            marked = msg.get("marked")
            if isinstance(marked, list):
                self.session.marked_paths = [str(p) for p in marked]
            self.window.destroy()
        elif action == "title":
            title = str(msg.get("title") or "svxiv")
            self.window.set_title(title)
        elif action == "fullscreen":
            if self._is_fullscreen:
                self.window.unfullscreen()
            else:
                self.window.fullscreen()
        elif action == "pin_focus":
            paths = msg.get("paths")
            if isinstance(paths, list) and paths:
                try:
                    target = write_focus_pins(paths)
                    self._toast(f"Pinned {len(paths)} item(s) → {target.name}")
                except OSError as exc:
                    self._toast(f"Pin failed: {exc}")
        elif action == "key_handler":
            key = str(msg.get("key") or "")
            paths = msg.get("paths") or []
            if key and isinstance(paths, list):
                self._dispatch_key_handler(key, [str(p) for p in paths])
        elif action == "reload_css":
            self.session.style_engine.clear_profile_cache()
            updates: dict[str, str] = {"user": self.session.style_engine.get_user_css()}
            for prof in ("publish", "explorer", "medallion"):
                updates[f"profile:{prof}"] = self.session.style_engine.get_profile_css(prof)
            payload = json.dumps(updates)
            eval_js(
                self.webview,
                f"window.__svxivPushCss && window.__svxivPushCss({payload});",
            )
            self._toast("Reloaded CSS from disk")

    def _dispatch_key_handler(self, key: str, paths: list[str]) -> None:
        def _worker() -> None:
            try:
                rc, stdout, stderr = run_key_handler(key, paths)
                note = stdout.strip().splitlines()[-1] if stdout.strip() else ""
                if rc == 0:
                    text = f"C-x {key}: {note}" if note else f"C-x {key} complete"
                else:
                    err = stderr.strip().splitlines()[-1] if stderr.strip() else f"exit {rc}"
                    text = f"C-x {key} failed: {err}"
                self._GLib.idle_add(self._after_key_handler, text, rc == 0)
            except FileNotFoundError as exc:
                self._GLib.idle_add(self._toast, str(exc))
            except Exception as exc:  # noqa: BLE001
                self._GLib.idle_add(self._toast, f"C-x {key} error: {exc}")

        threading.Thread(target=_worker, daemon=True).start()

    def _after_key_handler(self, text: str, should_reload: bool) -> bool:
        self._toast(text)
        if should_reload and not self._closed:
            eval_js(self.webview, "window.__svxivReloadCurrent && window.__svxivReloadCurrent();")
        return False

    def _toast(self, message: str) -> bool:
        if not self._closed:
            eval_js(
                self.webview,
                f"window.__svxivToast && window.__svxivToast({json.dumps(message)});",
            )
        return False

    def _on_destroy(self, _widget: Any) -> None:
        if self._closed:
            return
        self._closed = True
        if self._watch_source_id is not None:
            with contextlib.suppress(Exception):
                self._GLib.source_remove(self._watch_source_id)
            self._watch_source_id = None
        _SCHEME_HUB.unregister_session(self.session.session_id)
        if self._on_closed is not None:
            self._on_closed(list(self.session.marked_paths))


def run_standalone(items: list[MediaItem], config: ViewerConfig) -> list[str]:
    """Launch a standalone GTK3 + WebKit2GTK viewer window and return marked paths."""
    Gtk, _, _, _, _, _ = load_gtk_webkit()
    result_marked: list[str] = []

    def _done(marked: list[str]) -> None:
        result_marked.extend(marked)
        Gtk.main_quit()

    session = ViewerSession(items, config)
    win = SvxivWindow(session, on_closed=_done)
    win.show()
    Gtk.main()
    return result_marked


def run_daemon_server(socket_path: Path | None = None) -> None:
    """Start the warm GTK3 + WebKit2GTK daemon listening on a Unix domain socket."""
    Gtk, _, WebKit2, GLib, Gio, Soup = load_gtk_webkit()
    context = WebKit2.WebContext.get_default()
    _SCHEME_HUB.ensure_webkit_scheme(context, WebKit2, Gio, GLib, Soup)

    active_windows: dict[str, SvxivWindow] = {}

    def _handle_open(request: dict[str, Any], respond: Callable[[dict[str, Any]], None]) -> None:
        cfg = ViewerConfig.from_dict(request.get("config", {}))
        cwd = Path(request.get("cwd") or Path.cwd())
        raw_items = request.get("items") or []
        items = build_items_from_paths(raw_items, base_dir=cwd)
        if not items:
            respond({"ok": True, "marked": [], "exit_code": 0})
            return

        session = ViewerSession(items, cfg)
        wait_for_close = cfg.output_marked

        def _on_closed(marked: list[str]) -> None:
            active_windows.pop(session.session_id, None)
            if wait_for_close:
                respond({"ok": True, "marked": marked, "exit_code": 0})

        win = SvxivWindow(session, on_closed=_on_closed)
        active_windows[session.session_id] = win
        win.show()

        if not wait_for_close:
            respond({"ok": True, "marked": [], "exit_code": 0})

    listener = DaemonSocketListener(
        on_open=_handle_open,
        on_shutdown=Gtk.main_quit,
        socket_path=socket_path,
    )
    listener.start()
    io_watch_id = GLib.io_add_watch(
        listener.fileno(),
        GLib.IOCondition.IN,
        lambda _fd, _cond: listener.accept_once(),
    )
    try:
        Gtk.main()
    finally:
        GLib.source_remove(io_watch_id)
        listener.close()


__all__ = [
    "STATIC_DIR",
    "SvxivSchemeHub",
    "SvxivWindow",
    "ViewerDependencyError",
    "ViewerSession",
    "eval_js",
    "get_scheme_hub",
    "guess_mime_type",
    "load_gtk_webkit",
    "run_daemon_server",
    "run_standalone",
]
