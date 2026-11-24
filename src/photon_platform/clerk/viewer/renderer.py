"""Headless offscreen PNG renderer backed by WebKit2GTK ``get_snapshot()``."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .app import ViewerDependencyError, ViewerSession, get_scheme_hub, load_gtk_webkit
from .files import discover_items
from .models import MediaItem, ViewerConfig
from .svg_utils import extract_svg_metadata, read_svg_text


class ViewerDisplayError(RuntimeError):
    """Raised when no X11/Wayland display is available for offscreen rendering."""


def compute_render_size(
    item: MediaItem,
    *,
    width: int = 1200,
    height: int = 0,
) -> tuple[int, int]:
    """Compute target pixel ``(width, height)`` honoring an SVG's ``viewBox`` ratio.

    Args:
        item: Target media item to render.
        width: Requested output pixel width (default ``1200``).
        height: Requested output pixel height, or ``0`` to derive from aspect ratio.

    Returns:
        Clamped ``(width, height)`` integer pixel dimensions.
    """
    target_w = max(32, int(width))
    if height > 0:
        return target_w, max(32, int(height))

    if item.kind == "svg":
        try:
            meta = extract_svg_metadata(read_svg_text(item.path), item.path)
            svg_w = meta.get("width")
            svg_h = meta.get("height")
            if svg_w and svg_h and svg_w > 0 and svg_h > 0:
                derived_h = round(target_w * (float(svg_h) / float(svg_w)))
                return target_w, max(32, min(derived_h, 8192))
        except OSError:
            pass

    return target_w, max(32, round(target_w * 0.75))


def render_item_to_png(
    item: MediaItem,
    output_path: Path,
    config: ViewerConfig,
    *,
    timeout_ms: int = 15000,
) -> Path:
    """Render an SVG or raster item offscreen with full CSS cascade to a PNG file.

    Uses ``Gtk.OffscreenWindow`` + ``WebKit2.WebView.get_snapshot()`` through the
    exact same ``svxiv://`` URI scheme and Shadow DOM stylesheet cascade used by
    the interactive viewer.

    Args:
        item: Media item to render.
        output_path: Destination ``.png`` path (parent directories created automatically).
        config: Viewer configuration controlling theme, profile, and ``--css`` overrides.
        timeout_ms: Maximum wait time in milliseconds before aborting.

    Returns:
        Resolved path to the written PNG file.

    Raises:
        ViewerDependencyError: If GTK3/WebKit2GTK bindings are unavailable.
        ViewerDisplayError: If no display server is reachable (run under ``xvfb-run -a``).
        RuntimeError: If rendering times out or snapshot acquisition fails.
    """
    Gtk, Gdk, WebKit2, GLib, Gio, Soup = load_gtk_webkit()

    ok, _ = Gtk.init_check([])
    if not ok:
        raise ViewerDisplayError(
            "No X11/Wayland display available for offscreen WebKit2GTK rendering. "
            "Set DISPLAY or run with: xvfb-run -a svxiv --render ..."
        )

    width, height = compute_render_size(
        item,
        width=config.render_width,
        height=config.render_height,
    )
    render_cfg = ViewerConfig(
        paths=[str(item.path)],
        thumbnail_mode=False,
        output_marked=False,
        hide_bar=True,
        fullscreen=False,
        start_index=1,
        css_files=list(config.css_files),
        theme=config.normalized_theme(),
        profile=config.normalized_profile(),
        render_output=output_path,
        render_width=width,
        render_height=height,
    )
    session = ViewerSession([item], render_cfg, render_mode=True)

    context = WebKit2.WebContext.get_default()
    hub = get_scheme_hub()
    hub.ensure_webkit_scheme(context, WebKit2, Gio, GLib, Soup)
    hub.register_session(session)

    ucm = WebKit2.UserContentManager()
    ucm.register_script_message_handler("svxiv")

    webview = WebKit2.WebView.new_with_user_content_manager(ucm)
    bg = Gdk.RGBA()
    if render_cfg.normalized_theme() in ("light", "print"):
        bg.parse("#ffffff")
    elif render_cfg.normalized_theme() == "parchment":
        bg.parse("#f8f5ee")
    elif render_cfg.normalized_theme() == "checker":
        bg.parse("rgba(0,0,0,0)")
    else:
        bg.parse("#1e1e20")
    webview.set_background_color(bg)

    win = Gtk.OffscreenWindow()
    win.add(webview)
    win.set_default_size(width, height)
    webview.set_size_request(width, height)
    win.show_all()

    out_resolved = output_path.expanduser().resolve()
    out_resolved.parent.mkdir(parents=True, exist_ok=True)
    state: dict[str, Any] = {"done": False, "error": None, "snap_started": False}

    def _finish(error: str | None = None) -> None:
        if state["done"]:
            return
        state["done"] = True
        state["error"] = error
        hub.unregister_session(session.session_id)
        win.destroy()
        Gtk.main_quit()

    def _on_snapshot(wv: Any, result: Any) -> None:
        try:
            surface = wv.get_snapshot_finish(result)
            surface.write_to_png(str(out_resolved))
            _finish(None)
        except Exception as exc:  # noqa: BLE001
            _finish(f"WebKit snapshot failed: {exc}")

    def _trigger_snapshot() -> bool:
        if state["done"] or state["snap_started"]:
            return False
        state["snap_started"] = True
        opts = (
            WebKit2.SnapshotOptions.TRANSPARENT_BACKGROUND
            if render_cfg.normalized_theme() == "checker"
            else WebKit2.SnapshotOptions.NONE
        )
        webview.get_snapshot(
            WebKit2.SnapshotRegion.VISIBLE,
            opts,
            None,
            _on_snapshot,
        )
        return False

    def _on_message(_mgr: Any, js_res: Any) -> None:
        try:
            msg = json.loads(js_res.get_js_value().to_json(0))
        except Exception:  # noqa: BLE001
            return
        if isinstance(msg, dict) and msg.get("action") == "render_ready":
            # Allow one compositor paint tick after Shadow DOM + image decode completes
            GLib.timeout_add(60, _trigger_snapshot)
        elif isinstance(msg, dict) and msg.get("action") == "render_error":
            _finish(str(msg.get("error") or "Renderer error"))

    ucm.connect("script-message-received::svxiv", _on_message)
    timeout_id = GLib.timeout_add(
        timeout_ms,
        lambda: (_finish(f"Timed out after {timeout_ms}ms rendering {item.path.name}"), False)[1],
    )

    webview.load_uri(f"svxiv://app/{session.session_id}/index.html")
    Gtk.main()
    GLib.source_remove(timeout_id)

    if state["error"] is not None:
        raise RuntimeError(str(state["error"]))
    return out_resolved


def render_path_to_png(
    source_path: Path | str,
    output_path: Path | str,
    *,
    width: int = 1200,
    height: int = 0,
    theme: str = "dark",
    profile: str = "auto",
    css_files: list[Path] | None = None,
) -> Path:
    """Convenience API to render a single file path to PNG headlessly."""
    items = discover_items([str(source_path)])
    if not items:
        raise FileNotFoundError(f"Unsupported or missing media file: {source_path}")
    cfg = ViewerConfig(
        paths=[str(source_path)],
        css_files=list(css_files or ()),
        theme=theme,
        profile=profile,
        render_output=Path(output_path),
        render_width=width,
        render_height=height,
    )
    return render_item_to_png(items[0], Path(output_path), cfg)


def has_display_env() -> bool:
    """Return True if an X11 or Wayland display environment variable is present."""
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


__all__ = [
    "ViewerDependencyError",
    "ViewerDisplayError",
    "compute_render_size",
    "has_display_env",
    "render_item_to_png",
    "render_path_to_png",
]
