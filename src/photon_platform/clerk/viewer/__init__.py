"""Custom-CSS high-speed SVG & image viewer (``svxiv``) for PHOTON Clerk.

Core modules remain importable without GTK3/WebKit2GTK (``PyGObject``), while
launching the interactive GUI or headless renderer checks for ``gi`` lazily
with actionable install instructions.
"""

from __future__ import annotations

from .actions import default_focus_file, find_key_handler, run_key_handler, write_focus_pins
from .files import SKIP_DIRS, discover_items, find_paired_raster, find_repo_css
from .models import (
    DEFAULT_HEAVY_SVG_KB,
    PROFILES,
    RASTER_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
    SVG_EXTENSIONS,
    THEMES,
    MediaItem,
    ViewerConfig,
)
from .styles import StyleEngine, get_theme_css
from .svg_utils import (
    detect_svg_profile,
    extract_svg_metadata,
    prepare_svg_markup,
    rewrite_svg_asset_hrefs,
)

__all__ = [
    "DEFAULT_HEAVY_SVG_KB",
    "PROFILES",
    "RASTER_EXTENSIONS",
    "SKIP_DIRS",
    "SUPPORTED_EXTENSIONS",
    "SVG_EXTENSIONS",
    "THEMES",
    "MediaItem",
    "StyleEngine",
    "ViewerConfig",
    "default_focus_file",
    "detect_svg_profile",
    "discover_items",
    "extract_svg_metadata",
    "find_key_handler",
    "find_paired_raster",
    "find_repo_css",
    "get_theme_css",
    "prepare_svg_markup",
    "rewrite_svg_asset_hrefs",
    "run_key_handler",
    "write_focus_pins",
]
