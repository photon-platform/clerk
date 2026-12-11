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
    "delete_user_bookmark",
    "load_config",
    "load_merged_bookmarks",
    "load_openers",
    "load_services",
    "resolve_opener",
    "save_user_bookmark",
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
        command=("mpv", "--force-window=yes", "--player-operation-mode=pseudo-gui", "--"),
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
    """Build standard PHOTON quick-jump bookmarks aligned with Ranger ``rc.conf``."""
    home = Path.home()
    return {
        "p": projects_dir,
        "h": home,
        "/": Path("/"),
        "r": Path("/"),
        ".": home / ".photon",
        "D": home / "Downloads",
        "M": home / "Media",
        "m": Path("/mnt/md0"),
        "G": projects_dir / "geometor",
        "P": projects_dir / "photon-platform",
        "H": projects_dir / "harmonic-resonance",
        "W": projects_dir / "phi-WORKS",
        "A": projects_dir / "phiarchitect",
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
    user_bm_raw = _read_toml(cfg_dir / "bookmarks.toml")
    user_bm = user_bm_raw.get("bookmarks", {}) if isinstance(user_bm_raw.get("bookmarks"), dict) else {}
    for key, val in user_bm.items():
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


def _builtin_ecosystem_services(cfg: ClerkConfig) -> list[ServiceSpec]:
    """Build declarative specs for ``clerkd`` and known PHOTON/GEOMETOR/phi-WORKS Flask apps."""
    ws = cfg.projects_dir
    clerk_icon = Path(__file__).resolve().parent / "web" / "logo.png"
    specs: list[ServiceSpec] = [
        ServiceSpec(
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
            working_dir=ws,
            icon=str(clerk_icon) if clerk_icon.is_file() else None,
            app_id="org.photon.Clerk",
            auto_start=True,
        )
    ]

    # 1. phi-WORKS Manager (Flask factory on port 5000)
    mgr_dir = ws / "phi-WORKS" / "manager"
    if mgr_dir.is_dir():
        mgr_icon = mgr_dir / "src" / "phi_works" / "manager" / "static" / "phi-works-brand.png"
        specs.append(
            ServiceSpec(
                id="phi-works-manager",
                title="phi-WORKS Manager",
                command=(
                    str(mgr_dir / ".venv" / "bin" / "flask"),
                    "--app",
                    "phi_works.manager:create_app",
                    "run",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "5000",
                    "--no-reload",
                ),
                host="127.0.0.1",
                port=5000,
                working_dir=mgr_dir,
                icon=str(mgr_icon) if mgr_icon.is_file() else None,
                app_id="org.photon.PhiWorksManager",
                auto_start=True,
            )
        )

    # 2. Dots & Prayers (Flask SQLAlchemy app on port 5001)
    dots_dir = ws / "illumiphi" / "dots-and-prayers"
    if dots_dir.is_dir():
        dots_icon = dots_dir / "logo" / "logo-black.png"
        if not dots_icon.is_file():
            dots_icon = dots_dir / "logo" / "logo-trimmed.png"
        specs.append(
            ServiceSpec(
                id="dots-and-prayers",
                title="Dots & Prayers",
                command=(
                    str(dots_dir / ".venv" / "bin" / "flask"),
                    "--app",
                    "app:app",
                    "run",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "5001",
                    "--no-reload",
                ),
                host="127.0.0.1",
                port=5001,
                working_dir=dots_dir,
                icon=str(dots_icon) if dots_icon.is_file() else None,
                app_id="org.photon.DotsAndPrayers",
                auto_start=True,
            )
        )

    # 3. phi-WORKS Propagate (Flask seed propagation app on port 5002)
    prop_dir = ws / "phi-WORKS" / "propagate"
    if prop_dir.is_dir():
        prop_icon = ws / "phi-WORKS" / "manager" / "src" / "phi_works" / "manager" / "static" / "phi-works-brand.png"
        if not prop_icon.is_file():
            prop_icon = ws / "phi-WORKS" / "phi-works-logo.svg"
        specs.append(
            ServiceSpec(
                id="phi-works-propagate",
                title="phi-WORKS Propagate",
                command=(
                    str(prop_dir / ".venv" / "bin" / "flask"),
                    "--app",
                    "phi_works.propagate.app:create_app",
                    "run",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "5002",
                    "--no-reload",
                ),
                host="127.0.0.1",
                port=5002,
                working_dir=prop_dir,
                icon=str(prop_icon) if prop_icon.is_file() else None,
                app_id="org.photon.PhiWorksPropagate",
                auto_start=True,
            )
        )

    # 4. GEOMETOR Explorer (Flask symbolic geometry studio on port 4444)
    exp_dir = ws / "geometor" / "explorer"
    if exp_dir.is_dir():
        exp_icon = exp_dir / "docsrc" / "_static" / "logo.png"
        geo_py = ws / "geometor" / ".venv" / "bin" / "python"
        specs.append(
            ServiceSpec(
                id="geometor-explorer",
                title="GEOMETOR Explorer",
                command=(
                    str(geo_py),
                    "-c",
                    (
                        "from geometor.explorer import app as m; "
                        "m.new_model(); "
                        "m.app.run(host='127.0.0.1', port=4444, debug=False, use_reloader=False)"
                    ),
                ),
                host="127.0.0.1",
                port=4444,
                working_dir=exp_dir,
                icon=str(exp_icon) if exp_icon.is_file() else None,
                app_id="org.photon.GeometorExplorer",
                auto_start=True,
            )
        )

    # 5. Chordulator Studio (Harmonic Resonance accompaniment & synced teleprompter on port 7788)
    chord_dir = ws / "harmonic-resonance" / "chordulator"
    if chord_dir.is_dir():
        chord_icon = (
            chord_dir
            / "src"
            / "harmonic_resonance"
            / "chordulator"
            / "web"
            / "static"
            / "icon.svg"
        )
        specs.append(
            ServiceSpec(
                id="chordulator-studio",
                title="Chordulator Studio",
                command=(
                    str(chord_dir / "studio.sh"),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "7788",
                ),
                host="127.0.0.1",
                port=7788,
                working_dir=chord_dir,
                icon=str(chord_icon) if chord_icon.is_file() else None,
                app_id="org.photon.ChordulatorStudio",
                auto_start=True,
            )
        )

    # 6. GEOMETOR Press (Flask + SSE Collection & Production Studio on port 4455)
    press_dir = ws / "geometor" / "press"
    if press_dir.is_dir():
        press_icon = press_dir / "docsrc" / "_static" / "logo.png"
        geo_py = ws / "geometor" / ".venv" / "bin" / "python"
        specs.append(
            ServiceSpec(
                id="geometor-press",
                title="GEOMETOR Press",
                command=(
                    str(geo_py),
                    "-c",
                    (
                        f'import sys; sys.path.insert(0, "{press_dir / "src"}"); '
                        "from geometor.press.cli import run_cli; "
                        'raise SystemExit(run_cli(["serve", "--host", "127.0.0.1", "--port", "4455"]))'
                    ),
                ),
                host="127.0.0.1",
                port=4455,
                working_dir=press_dir,
                icon=str(press_icon) if press_icon.is_file() else None,
                app_id="org.photon.GeometorPress",
                auto_start=True,
            )
        )

    return specs


def load_services(config: ClerkConfig | None = None) -> list[ServiceSpec]:
    """Load declarative local web service specs from built-in discovery + ``services.toml``.

    Args:
        config: Optional Clerk configuration.

    Returns:
        List of configured :class:`ServiceSpec` definitions.
    """
    cfg = config or load_config()
    raw = _read_toml(cfg.config_dir / "services.toml")
    services: dict[str, ServiceSpec] = {s.id: s for s in _builtin_ecosystem_services(cfg)}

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


_RESERVED_G_CHORDS = frozenset({"g", "n", "t", "T", "c"})


def _write_bookmarks_toml(cfg_dir: Path, mapping: dict[str, str]) -> None:
    cfg_dir.mkdir(parents=True, exist_ok=True)
    lines = ["[bookmarks]"]
    for key in sorted(mapping):
        val = mapping[key].replace("\\", "\\\\").replace('"', '\\"')
        k_esc = key.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'"{k_esc}" = "{val}"')
    path = cfg_dir / "bookmarks.toml"
    tmp = path.with_suffix(".toml.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_merged_bookmarks(cfg: ClerkConfig) -> dict[str, str]:
    """Return merged default + ``config.toml`` + ``bookmarks.toml`` map preserving ``cfg.projects_dir``."""
    merged = {k: str(v) for k, v in _default_bookmarks(cfg.projects_dir).items()}
    merged.update({k: str(v) for k, v in cfg.bookmarks.items()})
    raw = _read_toml(cfg.config_dir / "bookmarks.toml")
    user_bm = raw.get("bookmarks", {}) if isinstance(raw.get("bookmarks"), dict) else {}
    for bk, bv in user_bm.items():
        if isinstance(bv, str) and bv.strip():
            merged[str(bk)] = str(Path(bv).expanduser())
    return merged


def save_user_bookmark(
    key: str,
    target_path: Path | str,
    *,
    config: ClerkConfig | None = None,
) -> dict[str, Any]:
    """Persist a single-character custom ``g<key>`` bookmark into ``bookmarks.toml``."""
    cfg = config or load_config()
    k = key.strip()
    if len(k) != 1 or k in _RESERVED_G_CHORDS:
        return {
            "ok": False,
            "error": f"Bookmark key must be 1 character and not in {sorted(_RESERVED_G_CHORDS)}",
        }
    resolved = str(Path(target_path).expanduser().resolve())
    raw = _read_toml(cfg.config_dir / "bookmarks.toml")
    current = {
        str(bk): str(bv)
        for bk, bv in (raw.get("bookmarks") or {}).items()
        if isinstance(bv, str) and bv.strip()
    }
    current[k] = resolved
    _write_bookmarks_toml(cfg.config_dir, current)
    merged = load_merged_bookmarks(cfg)
    return {"ok": True, "key": k, "path": resolved, "bookmarks": merged, "custom_keys": sorted(current)}


def delete_user_bookmark(
    key: str,
    *,
    config: ClerkConfig | None = None,
) -> dict[str, Any]:
    """Remove a custom bookmark from ``bookmarks.toml``."""
    cfg = config or load_config()
    k = key.strip()
    raw = _read_toml(cfg.config_dir / "bookmarks.toml")
    current = {
        str(bk): str(bv)
        for bk, bv in (raw.get("bookmarks") or {}).items()
        if isinstance(bv, str) and bv.strip()
    }
    removed = current.pop(k, None) is not None
    _write_bookmarks_toml(cfg.config_dir, current)
    merged = load_merged_bookmarks(cfg)
    return {"ok": True, "removed": removed, "key": k, "bookmarks": merged, "custom_keys": sorted(current)}
