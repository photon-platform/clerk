"""Unified configuration, file openers, jump bookmarks, and service specs for Clerk."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = [
    "DEFAULT_IGNORE_DIRS",
    "DEFAULT_OPENERS",
    "ClerkConfig",
    "OpenerRule",
    "ServiceSpec",
    "default_cache_dir",
    "default_config_dir",
    "default_projects_dir",
    "default_state_dir",
    "load_config",
    "load_openers",
    "load_services",
    "resolve_opener",
]

DEFAULT_IGNORE_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".doctrees",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".tox",
        ".nox",
        ".archive",
        "dist",
        "build",
    }
)


def default_config_dir() -> Path:
    """Return the XDG-compliant Clerk configuration directory."""
    if override := os.environ.get("CLERK_CONFIG_DIR"):
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "clerk"


def default_cache_dir() -> Path:
    """Return the XDG-compliant Clerk cache directory."""
    if override := os.environ.get("CLERK_CACHE_DIR"):
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".cache"
    return base / "clerk"


def default_state_dir() -> Path:
    """Return the XDG-compliant Clerk state directory."""
    if override := os.environ.get("CLERK_STATE_DIR"):
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return base / "clerk"


def default_projects_dir() -> Path:
    """Return the workspace root containing PHOTON/GEOMETOR org folders."""
    for env_key in ("CLERK_PROJECTS_DIR", "PHOTON_PROJECTS_BASE"):
        if override := os.environ.get(env_key):
            return Path(override).expanduser().resolve()
    return (Path.home() / "PROJECTS").resolve()


@dataclass(frozen=True)
class OpenerRule:
    """Declarative file-extension opener rule for Clerk."""

    name: str
    extensions: tuple[str, ...]
    command: tuple[str, ...]
    terminal: bool = False
    detach: bool = True

    def matches(self, path: Path) -> bool:
        """Return whether ``path`` matches this opener rule."""
        if "*" in self.extensions:
            return True
        return path.suffix.lower() in self.extensions

    def to_dict(self) -> dict[str, Any]:
        """Serialize rule to a JSON-friendly dictionary."""
        return {
            "name": self.name,
            "extensions": list(self.extensions),
            "command": list(self.command),
            "terminal": self.terminal,
            "detach": self.detach,
        }


DEFAULT_OPENERS: tuple[OpenerRule, ...] = (
    OpenerRule(
        name="svxiv",
        extensions=(".svg", ".svgz", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif"),
        command=("svxiv", "--"),
        terminal=False,
        detach=True,
    ),
    OpenerRule(
        name="mpv",
        extensions=(".mp4", ".mkv", ".mov", ".webm", ".avi", ".wav", ".flac", ".ogg", ".mp3", ".m4a", ".opus"),
        command=("mpv", "--keep-open=yes", "--"),
        terminal=False,
        detach=True,
    ),
    OpenerRule(
        name="pdf",
        extensions=(".pdf", ".djvu", ".epub"),
        command=("evince",),
        terminal=False,
        detach=True,
    ),
    OpenerRule(
        name="cad",
        extensions=(".fcstd", ".step", ".stp", ".stl"),
        command=("freecad",),
        terminal=False,
        detach=True,
    ),
    OpenerRule(
        name="audacity",
        extensions=(".aup4", ".aup3"),
        command=("audacity",),
        terminal=False,
        detach=True,
    ),
    OpenerRule(
        name="editor",
        extensions=(
            ".py",
            ".rst",
            ".md",
            ".txt",
            ".toml",
            ".yaml",
            ".yml",
            ".json",
            ".css",
            ".scss",
            ".js",
            ".ts",
            ".html",
            ".sh",
            ".scr",
            ".csml",
            ".csv",
            ".conf",
            ".ini",
            ".cfg",
            ".tex",
            ".rs",
        ),
        command=("nvim", "--"),
        terminal=True,
        detach=False,
    ),
    OpenerRule(
        name="xdg-open",
        extensions=("*",),
        command=("xdg-open",),
        terminal=False,
        detach=True,
    ),
)


@dataclass(frozen=True)
class ServiceSpec:
    """Declarative local desktop-web service specification (``systemd --user`` + App Shell)."""

    id: str
    title: str
    command: tuple[str, ...]
    host: str = "127.0.0.1"
    port: int = 7777
    working_dir: Path | None = None
    icon: str | None = None
    app_id: str | None = None
    auto_start: bool = True

    @property
    def url(self) -> str:
        """Return the base localhost URL for this service."""
        return f"http://{self.host}:{self.port}"

    def to_dict(self) -> dict[str, Any]:
        """Serialize service specification to a JSON-friendly dictionary."""
        return {
            "id": self.id,
            "title": self.title,
            "command": list(self.command),
            "host": self.host,
            "port": self.port,
            "url": self.url,
            "working_dir": str(self.working_dir) if self.working_dir else None,
            "icon": self.icon,
            "app_id": self.app_id or f"org.photon.{self.id}",
            "auto_start": self.auto_start,
        }


@dataclass(frozen=True)
class ClerkConfig:
    """Resolved Clerk configuration across workspace, cache, state, and UI settings."""

    projects_dir: Path
    config_dir: Path
    cache_dir: Path
    state_dir: Path
    editor: str = "nvim"
    terminal: str = "gnome-terminal"
    server_host: str = "127.0.0.1"
    server_port: int = 7777
    ignore_dirs: frozenset[str] = DEFAULT_IGNORE_DIRS
    bookmarks: dict[str, Path] = field(default_factory=dict)
    default_org_view: str = "action_needed"

    @property
    def census_db_path(self) -> Path:
        """Return the SQLite census cache database path."""
        return self.cache_dir / "census.sqlite"

    @property
    def focus_file_path(self) -> Path:
        """Return the shared Human-AI focus state file path."""
        return self.state_dir / "focus.json"

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration to a JSON-friendly dictionary."""
        return {
            "projects_dir": str(self.projects_dir),
            "config_dir": str(self.config_dir),
            "cache_dir": str(self.cache_dir),
            "state_dir": str(self.state_dir),
            "census_db_path": str(self.census_db_path),
            "focus_file_path": str(self.focus_file_path),
            "editor": self.editor,
            "terminal": self.terminal,
            "server_host": self.server_host,
            "server_port": self.server_port,
            "ignore_dirs": sorted(self.ignore_dirs),
            "bookmarks": {k: str(v) for k, v in self.bookmarks.items()},
            "default_org_view": self.default_org_view,
        }


def _read_toml(path: Path) -> dict[str, Any]:
    """Read a TOML file cleanly, returning an empty mapping if missing or unreadable."""
    if not path.is_file():
        return {}
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _default_bookmarks(projects_dir: Path) -> dict[str, Path]:
    """Build standard PHOTON quick-jump bookmarks."""
    home = Path.home()
    return {
        "P": projects_dir,
        "G": projects_dir / "geometor",
        "PP": projects_dir / "photon-platform",
        "H": projects_dir / "harmonic-resonance",
        "p": projects_dir / "phiarchitect",
        "W": projects_dir / "phi-WORKS",
        "M": home / "Media",
        "m": Path("/mnt/md0"),
        "D": home / "Downloads",
        ".": home / ".photon",
        "h": home,
    }


def load_config(config_dir: Path | None = None) -> ClerkConfig:
    """Load Clerk settings from ``~/.config/clerk/config.toml`` with clean defaults.

    Args:
        config_dir: Optional override directory containing ``config.toml``.

    Returns:
        Populated :class:`ClerkConfig` instance.
    """
    cfg_dir = (config_dir or default_config_dir()).expanduser()
    raw = _read_toml(cfg_dir / "config.toml")

    paths_sec = raw.get("paths", {}) if isinstance(raw.get("paths"), dict) else {}
    server_sec = raw.get("server", {}) if isinstance(raw.get("server"), dict) else {}
    ui_sec = raw.get("ui", {}) if isinstance(raw.get("ui"), dict) else {}
    bm_sec = raw.get("bookmarks", {}) if isinstance(raw.get("bookmarks"), dict) else {}

    projects_dir = (
        Path(paths_sec["projects_dir"]).expanduser().resolve()
        if "projects_dir" in paths_sec
        else default_projects_dir()
    )
    cache_dir = (
        Path(paths_sec["cache_dir"]).expanduser()
        if "cache_dir" in paths_sec
        else default_cache_dir()
    )
    state_dir = (
        Path(paths_sec["state_dir"]).expanduser()
        if "state_dir" in paths_sec
        else default_state_dir()
    )

    ignore_extra = raw.get("ignore_dirs", [])
    ignore_dirs = (
        DEFAULT_IGNORE_DIRS | frozenset(str(d) for d in ignore_extra)
        if isinstance(ignore_extra, list)
        else DEFAULT_IGNORE_DIRS
    )

    bookmarks = _default_bookmarks(projects_dir)
    for key, val in bm_sec.items():
        if isinstance(val, str) and val.strip():
            bookmarks[str(key)] = Path(val).expanduser()

    editor = str(ui_sec.get("editor") or os.environ.get("EDITOR") or "nvim")
    terminal = str(ui_sec.get("terminal") or "gnome-terminal")
    default_org_view = str(ui_sec.get("default_org_view") or "action_needed")
    server_host = str(server_sec.get("host") or "127.0.0.1")
    server_port = int(server_sec.get("port") or 7777)

    return ClerkConfig(
        projects_dir=projects_dir,
        config_dir=cfg_dir,
        cache_dir=cache_dir,
        state_dir=state_dir,
        editor=editor,
        terminal=terminal,
        server_host=server_host,
        server_port=server_port,
        ignore_dirs=ignore_dirs,
        bookmarks=bookmarks,
        default_org_view=default_org_view,
    )


def load_openers(config: ClerkConfig | None = None) -> list[OpenerRule]:
    """Load declarative opener rules from ``openers.toml`` prepended to defaults.

    Args:
        config: Optional :class:`ClerkConfig` providing ``config_dir``.

    Returns:
        Ordered list of :class:`OpenerRule` entries (first match wins).
    """
    cfg = config or load_config()
    raw = _read_toml(cfg.config_dir / "openers.toml")
    custom_rules: list[OpenerRule] = []

    raw_rules = raw.get("rules", [])
    if isinstance(raw_rules, list):
        for idx, item in enumerate(raw_rules):
            if not isinstance(item, dict):
                continue
            exts = item.get("extensions", [])
            cmd = item.get("command", [])
            if not isinstance(exts, list) or not isinstance(cmd, list) or not cmd:
                continue
            norm_exts = tuple(
                e.lower() if e == "*" or e.startswith(".") else f".{e.lower()}"
                for e in exts
                if isinstance(e, str) and e.strip()
            )
            if not norm_exts:
                continue
            custom_rules.append(
                OpenerRule(
                    name=str(item.get("name") or f"custom-{idx}"),
                    extensions=norm_exts,
                    command=tuple(str(c) for c in cmd),
                    terminal=bool(item.get("terminal", False)),
                    detach=bool(item.get("detach", not bool(item.get("terminal", False)))),
                )
            )

    return [*custom_rules, *DEFAULT_OPENERS]


def resolve_opener(path: Path | str, config: ClerkConfig | None = None) -> OpenerRule:
    """Resolve the first matching :class:`OpenerRule` for ``path``.

    Args:
        path: Target file path.
        config: Optional Clerk configuration.

    Returns:
        The matching :class:`OpenerRule` (falls back to ``xdg-open``).
    """
    target = Path(path)
    for rule in load_openers(config):
        if rule.matches(target):
            return rule
    return DEFAULT_OPENERS[-1]


def load_services(config: ClerkConfig | None = None) -> list[ServiceSpec]:
    """Load declarative local web service specs from ``services.toml`` plus ``clerkd``.

    Args:
        config: Optional Clerk configuration.

    Returns:
        List of configured :class:`ServiceSpec` definitions.
    """
    cfg = config or load_config()
    default_clerkd = ServiceSpec(
        id="clerkd",
        title="PHOTON Clerk",
        command=(
            str(Path.home() / ".local" / "bin" / "clerk"),
            "serve",
            "--host",
            cfg.server_host,
            "--port",
            str(cfg.server_port),
        ),
        host=cfg.server_host,
        port=cfg.server_port,
        working_dir=cfg.projects_dir,
        app_id="org.photon.Clerk",
        auto_start=True,
    )

    raw = _read_toml(cfg.config_dir / "services.toml")
    services: dict[str, ServiceSpec] = {"clerkd": default_clerkd}

    raw_services = raw.get("services", {})
    if isinstance(raw_services, dict):
        for svc_id, entry in raw_services.items():
            if not isinstance(entry, dict):
                continue
            cmd = entry.get("command", [])
            if not isinstance(cmd, list) or not cmd:
                continue
            wd = entry.get("working_dir")
            services[str(svc_id)] = ServiceSpec(
                id=str(svc_id),
                title=str(entry.get("title") or svc_id),
                command=tuple(str(c) for c in cmd),
                host=str(entry.get("host") or "127.0.0.1"),
                port=int(entry.get("port") or 7777),
                working_dir=Path(wd).expanduser() if isinstance(wd, str) and wd else None,
                icon=str(entry["icon"]) if isinstance(entry.get("icon"), str) else None,
                app_id=str(entry["app_id"]) if isinstance(entry.get("app_id"), str) else None,
                auto_start=bool(entry.get("auto_start", True)),
            )

    return list(services.values())
