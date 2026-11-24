"""Core data models and constants for the ``svxiv`` SVG & image viewer."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

THEMES: tuple[str, ...] = ("dark", "light", "parchment", "print", "checker")
PROFILES: tuple[str, ...] = ("auto", "publish", "explorer", "medallion", "raw")

SVG_EXTENSIONS: frozenset[str] = frozenset({".svg", ".svgz"})
RASTER_EXTENSIONS: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif"}
)
SUPPORTED_EXTENSIONS: frozenset[str] = SVG_EXTENSIONS | RASTER_EXTENSIONS

DEFAULT_HEAVY_SVG_KB: int = 350

MediaKind = Literal["svg", "raster"]


@dataclass(slots=True)
class MediaItem:
    """Represents a single discovered SVG or raster image file with sibling metadata."""

    index: int
    path: Path
    kind: MediaKind
    size_bytes: int = 0
    paired_raster: Path | None = None
    repo_css: Path | None = None
    display_rel: str = ""

    def to_dict(self, *, repo_css_id: str | None = None) -> dict[str, Any]:
        """Serialize item metadata into a compact payload for the WebKit UI."""
        return {
            "i": self.index,
            "name": self.path.name,
            "path": str(self.path),
            "rel": self.display_rel or self.path.name,
            "kind": self.kind,
            "size": self.size_bytes,
            "hasPaired": self.paired_raster is not None,
            "repoCssId": repo_css_id,
        }


@dataclass(slots=True)
class ViewerConfig:
    """Configuration options controlling ``svxiv`` CLI, GUI, daemon, and render modes."""

    paths: list[str] = field(default_factory=list)
    thumbnail_mode: bool = False
    output_marked: bool = False
    hide_bar: bool = False
    fullscreen: bool = False
    start_index: int = 1
    recursive: bool = False
    from_stdin: bool = False
    css_files: list[Path] = field(default_factory=list)
    theme: str = "dark"
    profile: str = "auto"
    daemon: bool = False
    no_daemon: bool = False
    render_output: Path | None = None
    render_width: int = 1200
    render_height: int = 0
    heavy_svg_kb: int = DEFAULT_HEAVY_SVG_KB
    title: str | None = None

    def normalized_theme(self) -> str:
        """Return a validated theme identifier, falling back to ``dark``."""
        return self.theme if self.theme in THEMES else "dark"

    def normalized_profile(self) -> str:
        """Return a validated CSS profile identifier, falling back to ``auto``."""
        return self.profile if self.profile in PROFILES else "auto"

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration for JSON-RPC transmission to the warm daemon."""
        return {
            "paths": list(self.paths),
            "thumbnail_mode": self.thumbnail_mode,
            "output_marked": self.output_marked,
            "hide_bar": self.hide_bar,
            "fullscreen": self.fullscreen,
            "start_index": self.start_index,
            "recursive": self.recursive,
            "from_stdin": self.from_stdin,
            "css_files": [str(p) for p in self.css_files],
            "theme": self.normalized_theme(),
            "profile": self.normalized_profile(),
            "daemon": self.daemon,
            "no_daemon": self.no_daemon,
            "render_output": str(self.render_output) if self.render_output else None,
            "render_width": self.render_width,
            "render_height": self.render_height,
            "heavy_svg_kb": self.heavy_svg_kb,
            "title": self.title,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ViewerConfig:
        """Reconstruct a :class:`ViewerConfig` from a JSON-RPC dictionary."""
        raw_render = data.get("render_output")
        return cls(
            paths=[str(p) for p in data.get("paths", [])],
            thumbnail_mode=bool(data.get("thumbnail_mode", False)),
            output_marked=bool(data.get("output_marked", False)),
            hide_bar=bool(data.get("hide_bar", False)),
            fullscreen=bool(data.get("fullscreen", False)),
            start_index=max(1, int(data.get("start_index", 1))),
            recursive=bool(data.get("recursive", False)),
            from_stdin=bool(data.get("from_stdin", False)),
            css_files=[Path(p) for p in data.get("css_files", [])],
            theme=str(data.get("theme", "dark")),
            profile=str(data.get("profile", "auto")),
            daemon=bool(data.get("daemon", False)),
            no_daemon=bool(data.get("no_daemon", False)),
            render_output=Path(raw_render) if raw_render else None,
            render_width=int(data.get("render_width", 1200)),
            render_height=int(data.get("render_height", 0)),
            heavy_svg_kb=int(data.get("heavy_svg_kb", DEFAULT_HEAVY_SVG_KB)),
            title=data.get("title"),
        )


__all__ = [
    "DEFAULT_HEAVY_SVG_KB",
    "PROFILES",
    "RASTER_EXTENSIONS",
    "SUPPORTED_EXTENSIONS",
    "SVG_EXTENSIONS",
    "THEMES",
    "MediaItem",
    "MediaKind",
    "ViewerConfig",
]
