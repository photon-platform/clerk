"""Six-level context detection, archetype classification, and AI process routing."""

from __future__ import annotations

import re
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

__all__ = [
    "ARCHETYPES",
    "Context",
    "NodeContext",
    "NodeLevel",
    "classify_file_kind",
    "detect_archetype_and_capabilities",
    "determine_context",
    "route_processes",
]

NodeLevel = Literal["filesystem", "workspace", "org", "repo", "subtree", "file"]

ARCHETYPES: tuple[str, ...] = (
    "codex",
    "catalog",
    "code",
    "portal",
    "studio",
    "music",
    "cad",
    "seer",
    "webapp",
    "infra",
    "archive",
    "generic",
)

_SUBTREE_NAMES: dict[str, str] = {
    "src": "src",
    "tests": "tests",
    "docsrc": "docsrc",
    "docs": "docs",
    "resources": "resources",
    "videos": "videos",
    "episodes": "episodes",
    "tracks": "tracks",
    "editions": "editions",
    "model_3d": "model_3d",
    "ingetrazo_3d": "model_3d",
    "tower_3d": "model_3d",
    "projects": "cad_projects",
    "components": "cad_components",
    "demos": "demos",
    "scripts": "scripts",
    "skills": "skills",
    "agents": "agents",
    "todos": "todos",
    "tasks": "tasks",
    "reports": "reports",
}

_FOLIO_SCAN_RE = re.compile(r"^\d{3,4}\.(png|jpg|jpeg|webp)$", re.IGNORECASE)
_FOLIO_PLATE_SVG_RE = re.compile(r"^\d{3,4}\.g\d+\.svg$", re.IGNORECASE)
_SVG_EXTS = frozenset({".svg", ".svgz"})
_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".tif", ".tiff"})
_VIDEO_EXTS = frozenset({".mp4", ".mkv", ".mov", ".webm", ".avi"})
_AUDIO_EXTS = frozenset({".wav", ".flac", ".ogg", ".mp3", ".m4a", ".opus"})
_CAD_EXTS = frozenset({".fcstd", ".fcbak", ".fcmat", ".step", ".stp", ".stl", ".obj"})
_MANIFEST_EXTS = frozenset({".toml", ".json", ".yaml", ".yml"})


def classify_file_kind(path: Path) -> str:
    """Classify an individual file into a semantic Clerk file kind.

    Args:
        path: File path to inspect.

    Returns:
        Semantic file kind identifier (e.g. ``"python"``, ``"folio_svg"``).
    """
    name = path.name
    ext = path.suffix.lower()

    if ext == ".py":
        return "python"
    if ext == ".rs":
        return "rust"
    if ext == ".rst":
        if re.match(r"^\d{3,4}\.rst$", name):
            return "rst_codex"
        return "rst_doc"
    if ext == ".md":
        return "markdown"
    if _FOLIO_PLATE_SVG_RE.match(name):
        return "folio_svg"
    if name == "medallion.svg":
        return "medallion_svg"
    if ext in _SVG_EXTS:
        return "media_svg"
    if _FOLIO_SCAN_RE.match(name):
        return "folio_scan"
    if ext in _IMAGE_EXTS:
        return "media_image"
    if ext in _VIDEO_EXTS:
        return "media_video"
    if ext in _AUDIO_EXTS:
        return "media_audio"
    if ext == ".scr" or name in {"camera_path.json", "motion.json", "youtube.json", "STUDIO.md"}:
        return "studio_script"
    if ext in _CAD_EXTS:
        return "cad_model"
    if ext in {".csml", ".aup4", ".mid", ".sf2"} or name == "tracks.csv":
        return "music_manifest"
    if ext == ".pdf":
        return "pdf"
    if ext in {".html", ".htm", ".css", ".scss", ".js", ".ts"}:
        return "web_asset"
    if ext in _MANIFEST_EXTS:
        return "config_manifest"
    return "other"


def _peek_rst_meta(rst_path: Path) -> dict[str, str]:
    """Read leading Sphinx field-list metadata lines from an RST file."""
    meta: dict[str, str] = {}
    if not rst_path.is_file():
        return meta
    try:
        text = rst_path.read_text(encoding="utf-8", errors="ignore")[:3000]
        for line in text.splitlines()[:35]:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith(":") and ":" in stripped[1:]:
                key, value = stripped[1:].split(":", 1)
                meta[key.strip()] = value.strip()
            elif not stripped.startswith(".."):
                break
    except OSError:
        pass
    return meta


def _has_book_layout(docsrc_dir: Path) -> bool:
    """Return whether ``docsrc`` declares ``:layout: book`` or ``:book_title:``."""
    if not docsrc_dir.is_dir():
        return False
    root_idx = docsrc_dir / "index.rst"
    if root_idx.is_file():
        meta = _peek_rst_meta(root_idx)
        if meta.get("layout") == "book" or "book_title" in meta:
            return True
    try:
        for entry in docsrc_dir.iterdir():
            if not entry.is_dir() or entry.name.startswith((".", "_")):
                continue
            idx = entry / "index.rst"
            if idx.is_file():
                meta = _peek_rst_meta(idx)
                if meta.get("layout") == "book" or "book_title" in meta:
                    return True
    except OSError:
        pass
    return False


def _has_mcp_script(pyproject_data: dict[str, Any]) -> bool:
    """Return whether ``pyproject.toml`` exposes an MCP CLI entry point."""
    scripts = pyproject_data.get("project", {}).get("scripts", {})
    if not isinstance(scripts, dict):
        return False
    return any(str(name).endswith("-mcp") or "mcp" in str(target) for name, target in scripts.items())


def _is_uv_workspace_member(project_root: Path) -> bool:
    """Check whether the parent org's ``pyproject.toml`` lists this repo as a uv workspace member."""
    org_pyproject = project_root.parent / "pyproject.toml"
    if not org_pyproject.is_file():
        return False
    try:
        data = tomllib.loads(org_pyproject.read_text(encoding="utf-8"))
        members = data.get("tool", {}).get("uv", {}).get("workspace", {}).get("members", [])
        if isinstance(members, list):
            return project_root.name in {str(m).strip("/") for m in members}
    except (OSError, tomllib.TOMLDecodeError):
        pass
    return False


def _has_direct_ext(directory: Path, exts: frozenset[str]) -> bool:
    """Check quickly whether any direct child of ``directory`` matches ``exts``."""
    try:
        for entry in directory.iterdir():
            if entry.is_file() and entry.suffix.lower() in exts:
                return True
    except OSError:
        pass
    return False


def _has_non_git_project_markers(directory: Path) -> bool:
    """Detect standalone non-git project roots (CAD, Studio, Web, Music)."""
    if (directory / "videos" / "STUDIO.md").is_file():
        return True
    if (directory / "episodes" / "STUDIO.md").is_file():
        return True
    if (directory / "docsrc" / "conf.py").is_file():
        return True
    if (directory / "tracks").is_dir():
        return True
    if (directory / "index.html").is_file():
        return True
    return _has_direct_ext(directory, frozenset({".fcstd"}))


def detect_archetype_and_capabilities(
    project_root: Path,
    *,
    org_name: str | None = None,
) -> tuple[str, frozenset[str]]:
    """Infer the primary repository archetype and composable capability flags.

    Args:
        project_root: Repository or standalone project root directory.
        org_name: Optional organization directory name.

    Returns:
        Tuple of ``(primary_archetype, capabilities)``.
    """
    caps: set[str] = set()
    name = project_root.name

    has_git = (project_root / ".git").exists()
    if has_git:
        caps.add("git")

    pyproject_path = project_root / "pyproject.toml"
    pyproject_data: dict[str, Any] = {}
    if pyproject_path.is_file():
        try:
            pyproject_data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            pyproject_data = {}

    has_src = (project_root / "src").is_dir()
    if pyproject_path.is_file() and has_src:
        caps.add("python_pkg")
    if _is_uv_workspace_member(project_root):
        caps.add("uv_member")
    if _has_mcp_script(pyproject_data) or (project_root / "scripts" / "ingetrazo_mcp.py").is_file():
        caps.add("mcp_server")

    if (project_root / "skills").is_dir() or (project_root / "agents").is_dir():
        caps.add("agent_host")

    if (project_root / "tests").is_dir():
        caps.add("has_tests")

    docsrc_dir = project_root / "docsrc"
    docs_dir = project_root / "docs"
    has_docsrc = docsrc_dir.is_dir()
    has_docs_html = (docs_dir / "index.html").is_file()
    has_root_html = (project_root / "index.html").is_file()
    if has_docs_html or has_root_html:
        caps.add("has_site")
    if has_docsrc and (docsrc_dir / "conf.py").is_file():
        caps.add("sphinx_docs")
    if has_docsrc and ((docsrc_dir / "log").is_dir() or (docsrc_dir / "logs").is_dir()):
        caps.add("has_logs")
    if (
        (has_docsrc and ((docsrc_dir / "todos").is_dir() or (docsrc_dir / "todos.rst").is_file()))
        or (project_root / "todos").is_dir()
    ):
        caps.add("has_todos")

    is_book_codex = _has_book_layout(docsrc_dir)
    if is_book_codex:
        caps.add("book_codex")

    res_dir = project_root / "resources"
    has_folio_map = False
    has_folio_reviews = False
    has_catalog_manifest = False
    has_concordance = False
    has_apparatus = False
    if res_dir.is_dir():
        has_catalog_manifest = (res_dir / "catalog_manifest.json").is_file()
        has_concordance = (res_dir / "concordance.json").is_file()
        has_folio_map = (res_dir / "folio_map.json").is_file()
        has_folio_reviews = (res_dir / "folio_reviews.json").is_file()
        has_apparatus = any(
            (res_dir / fn).is_file() for fn in ("persons.json", "citations.json", "glossary.json")
        )
        try:
            for sub in res_dir.iterdir():
                if sub.is_file() and _FOLIO_SCAN_RE.match(sub.name):
                    caps.add("folio_scans")
                    continue
                if not sub.is_dir() or sub.name.startswith("."):
                    continue
                if (sub / "folio_map.json").is_file() or (sub / "structure_map.json").is_file():
                    has_folio_map = True
                if (sub / "folio_reviews.json").is_file():
                    has_folio_reviews = True
                if (sub / "pdfs").is_dir():
                    caps.add("folio_scans")
                if "folio_scans" not in caps:
                    for child in _safe_iterdir(sub):
                        if child.is_file() and _FOLIO_SCAN_RE.match(child.name):
                            caps.add("folio_scans")
                            break
                if any(
                    (sub / fn).is_file()
                    for fn in ("persons.json", "citations.json", "glossary.json")
                ):
                    has_apparatus = True
        except OSError:
            pass

    if has_folio_map or has_folio_reviews:
        caps.add("folio_scans")
    if has_folio_reviews:
        caps.add("folio_review")
    if has_apparatus:
        caps.add("scholarly_apparatus")

    has_studio = (
        (project_root / "videos" / "STUDIO.md").is_file()
        or (project_root / "episodes" / "STUDIO.md").is_file()
    )
    if has_studio:
        caps.add("studio_video")
    if (project_root / "videos").is_dir() or (project_root / "episodes").is_dir():
        caps.add("has_videos")

    has_music = (
        (project_root / "tracks").is_dir()
        or (project_root / "soundfonts").is_dir()
        or org_name == "harmonic-resonance"
    )
    if (project_root / "tracks").is_dir() or (project_root / "soundfonts").is_dir():
        caps.add("has_audio")

    has_cad = (
        (project_root / "ingetrazo.spec").is_file()
        or (project_root / "model_3d").is_dir()
        or (project_root / "ingetrazo_3d").is_dir()
        or (project_root / "tower_3d").is_dir()
        or ((project_root / "components").is_dir() and (project_root / "projects").is_dir())
        or _has_direct_ext(project_root, frozenset({".fcstd"}))
    )
    if has_cad:
        caps.add("has_cad")

    if (docsrc_dir / "_static" / "medallion.svg").is_file():
        caps.add("has_medallion")
        caps.add("has_svgs")
    if (docsrc_dir / "_static" / "social" / "banner.png").is_file():
        caps.add("has_social_banners")
        caps.add("has_images")

    has_sessions = any(
        entry.is_dir() and entry.name.startswith("sessions")
        for entry in _safe_iterdir(project_root)
    )
    has_flask_webapp = (
        (project_root / "app.py").is_file()
        or ((project_root / "data").is_dir() and (project_root / "src").is_dir() and not has_docsrc)
    )

    # Determine primary archetype in descending specificity
    if name.startswith(".") or name in {"nvim", "action-deploy-sphinx-gh-pages"} or (
        org_name and name == org_name
    ):
        archetype = "infra"
    elif (
        name.startswith("_")
        or name.endswith((".bak", ".old"))
        or (org_name or "").endswith("-research")
        or name == "mlt"
    ):
        archetype = "archive"
    elif name.startswith("seer") or has_sessions:
        archetype = "seer"
    elif has_cad and not is_book_codex and name not in {"elementarium"}:
        archetype = "cad"
    elif (project_root / "tracks").is_dir() or (
        org_name == "harmonic-resonance" and not name.endswith(".github.io")
    ):
        archetype = "music"
    elif has_studio and not has_src and not is_book_codex:
        archetype = "studio"
    elif has_catalog_manifest or (
        is_book_codex
        and has_concordance
        and not has_folio_map
        and "folio_scans" not in caps
    ):
        archetype = "catalog"
    elif is_book_codex or has_folio_map or (has_apparatus and "folio_scans" in caps):
        archetype = "codex"
    elif (
        name.endswith((".com", ".github.io"))
        or (project_root / "CNAME").is_file()
        or ((has_docsrc or has_docs_html) and not has_src and not has_flask_webapp)
    ):
        archetype = "portal"
    elif has_flask_webapp or (
        org_name == "illumiphi" and not has_src and not has_docsrc
    ):
        archetype = "webapp"
    elif "python_pkg" in caps:
        archetype = "code"
    elif has_music:
        archetype = "music"
    else:
        archetype = "generic"

    return archetype, frozenset(caps)


def _safe_iterdir(path: Path) -> list[Path]:
    """Return directory children cleanly without raising on permissions errors."""
    try:
        return list(path.iterdir())
    except OSError:
        return []


def route_processes(
    *,
    archetype: str,
    capabilities: frozenset[str],
    subtree: str | None = None,
    org_name: str | None = None,
    repo_name: str | None = None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Map node archetype, capabilities, and subtree to governing skills and MCP servers.

    Args:
        archetype: Primary repository archetype.
        capabilities: Composable capability flag set.
        subtree: Optional active subtree (e.g. ``"videos"``, ``"docsrc"``).
        org_name: Optional organization name.
        repo_name: Optional repository name.

    Returns:
        Tuple of ``(governing_skills, companion_mcp_servers)``.
    """
    skills: list[str] = []
    mcps: list[str] = ["clerk"]

    def _add_skill(name: str) -> None:
        if name not in skills:
            skills.append(name)

    def _add_mcp(name: str) -> None:
        if name not in mcps:
            mcps.append(name)

    if "git" in capabilities:
        _add_skill("clerk-branch")
        _add_skill("clerk-rollup")

    if (
        archetype == "codex"
        or "book_codex" in capabilities
        or "folio_scans" in capabilities
    ):
        _add_skill("scriptorium-codex")
        _add_mcp("publish")

    if "sphinx_docs" in capabilities or subtree in {"docsrc", "docs"}:
        _add_skill("publish")
        _add_mcp("publish")

    if (
        archetype == "studio"
        or "studio_video" in capabilities
        or subtree in {"videos", "episodes"}
    ):
        _add_skill("studio")
        _add_mcp("studio")

    if (
        org_name == "geometor"
        and (
            archetype == "catalog"
            or repo_name in {"model", "explorer", "elements", "constructions", "divine"}
        )
    ):
        _add_skill("geometor-construct")

    if archetype == "cad" or repo_name in {"ingetrazo", "mountangel", "elementarium"}:
        _add_mcp("ingetrazo")

    return tuple(skills), tuple(mcps)


def _compute_docs_status(project_root: Path) -> str:
    """Return ``'fresh'``, ``'stale'``, ``'missing'``, or ``'none'`` for Sphinx docs."""
    docsrc = project_root / "docsrc"
    if not docsrc.is_dir():
        return "none"
    docs_dir = project_root / "docs"
    docs_index = docs_dir / "index.html"
    if not docs_index.is_file():
        return "missing"
    try:
        built_mtime = docs_index.stat().st_mtime
    except OSError:
        return "missing"
    for marker in (".buildinfo", "objects.inv", "searchindex.js"):
        try:
            mp = docs_dir / marker
            if mp.is_file():
                built_mtime = max(built_mtime, mp.stat().st_mtime)
        except OSError:
            pass

    # Quick check against top-level docsrc files and conf.py
    for candidate in (docsrc / "conf.py", docsrc / "index.rst"):
        try:
            if candidate.is_file() and candidate.stat().st_mtime > built_mtime:
                return "stale"
        except OSError:
            pass
    return "fresh"


@dataclass
class Context:
    """Resolved 6-level filesystem, archetype, git, and AI process context."""

    path: Path
    org_name: str | None = None
    repo_name: str | None = None
    project_root: Path | None = None
    git_branch: str | None = None
    is_dirty: bool = False
    level: NodeLevel = "filesystem"
    workspace_root: Path | None = None
    org_root: Path | None = None
    subtree: str | None = None
    file_kind: str | None = None
    archetype: str = "generic"
    capabilities: frozenset[str] = field(default_factory=frozenset)
    governing_skills: tuple[str, ...] = field(default_factory=tuple)
    companion_mcp_servers: tuple[str, ...] = field(default_factory=lambda: ("clerk",))
    health_flags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_project(self) -> bool:
        """Return whether ``path`` sits inside a detected repository/project root."""
        return self.project_root is not None

    @property
    def is_src(self) -> bool:
        """Return whether ``path`` is inside a ``src`` subtree."""
        return self.subtree == "src" or self.path.match("**/src*") or "src" in self.path.parts

    @property
    def is_docs(self) -> bool:
        """Return whether ``path`` is inside ``docs`` or ``docsrc``."""
        return (
            self.subtree in {"docs", "docsrc"}
            or any(self.path.match(f"**/{d}*") for d in ("docs", "docsrc"))
            or any(d in self.path.parts for d in ("docs", "docsrc"))
        )

    @property
    def is_tests(self) -> bool:
        """Return whether ``path`` is inside a ``tests`` subtree."""
        return self.subtree == "tests" or self.path.match("**/tests*") or "tests" in self.path.parts

    def to_dict(self) -> dict[str, Any]:
        """Serialize the context to a JSON-compatible dictionary."""
        return {
            "path": str(self.path),
            "level": self.level,
            "workspace_root": str(self.workspace_root) if self.workspace_root else None,
            "org_name": self.org_name,
            "org_root": str(self.org_root) if self.org_root else None,
            "repo_name": self.repo_name,
            "project_root": str(self.project_root) if self.project_root else None,
            "subtree": self.subtree,
            "file_kind": self.file_kind,
            "is_project": self.is_project,
            "archetype": self.archetype,
            "capabilities": sorted(self.capabilities),
            "git_branch": self.git_branch,
            "is_dirty": self.is_dirty,
            "health_flags": list(self.health_flags),
            "governing_skills": list(self.governing_skills),
            "companion_mcp_servers": list(self.companion_mcp_servers),
        }

    def export_for_agent(self) -> str:
        """Export the current context as a structured text summary for agents.

        Returns:
            Newline-delimited key/value summary of the detected context.
        """
        lines = [
            f"PATH: {self.path}",
            f"LEVEL: {self.level}",
            f"ORG: {self.org_name or 'N/A'}",
            f"REPO: {self.repo_name or 'N/A'}",
            f"ARCHETYPE: {self.archetype}",
            f"BRANCH: {self.git_branch or 'N/A'}",
            f"DIRTY: {self.is_dirty}",
            f"TYPE: {'Project' if self.is_project else 'Generic'}",
        ]
        if self.subtree:
            lines.append(f"SUBTREE: {self.subtree}")
        if self.file_kind:
            lines.append(f"FILE_KIND: {self.file_kind}")
        if self.capabilities:
            lines.append(f"CAPABILITIES: {', '.join(sorted(self.capabilities))}")
        if self.health_flags:
            lines.append(f"HEALTH: {', '.join(self.health_flags)}")
        if self.governing_skills:
            lines.append(f"SKILLS: {', '.join(self.governing_skills)}")
        if self.companion_mcp_servers:
            lines.append(f"MCP: {', '.join(self.companion_mcp_servers)}")
        if self.is_src:
            lines.append("CONTEXT: Source Code")
        if self.is_docs:
            lines.append("CONTEXT: Documentation")
        if self.is_tests:
            lines.append("CONTEXT: Tests")

        return "\n".join(lines)


NodeContext = Context


def _probe_git(project_root: Path) -> tuple[str | None, bool]:
    """Query git branch and porcelain dirty state for ``project_root``."""
    if not (project_root / ".git").exists():
        return None, False
    try:
        branch = (
            subprocess.check_output(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=project_root,
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .strip()
        )
        status = (
            subprocess.check_output(
                ["git", "--no-optional-locks", "status", "--porcelain"],
                cwd=project_root,
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .strip()
        )
        return branch, bool(status)
    except (OSError, subprocess.SubprocessError):
        return None, False


def _detect_subtree(resolved_dir: Path, project_root: Path) -> str | None:
    """Identify the semantic subtree relative to ``project_root``."""
    try:
        rel = resolved_dir.relative_to(project_root)
    except ValueError:
        return None
    if not rel.parts:
        return None
    first = rel.parts[0]
    if first in _SUBTREE_NAMES:
        return _SUBTREE_NAMES[first]
    if first.startswith("sessions"):
        return "sessions"
    return first


def determine_context(path: Path | str) -> Context:
    """Determine the 6-level workspace/repository/process context for ``path``.

    Handles arbitrary OS paths, the ``PROJECTS`` workspace root, organization
    directories (even when an org-level ``pyproject.toml`` workspace manifest is
    present), git and non-git project roots, semantic subtrees, and files.

    Args:
        path: Directory or file path to inspect.

    Returns:
        Populated :class:`Context` instance.
    """
    resolved = Path(path).expanduser().resolve()
    is_file = resolved.is_file()
    search_start = resolved.parent if is_file else resolved

    context = Context(path=resolved)
    if is_file:
        context.file_kind = classify_file_kind(resolved)

    # Locate workspace root (`PROJECTS`) in ancestry if present
    parts = search_start.parts
    if "PROJECTS" in parts:
        ws_idx = len(parts) - 1 - parts[::-1].index("PROJECTS")
        context.workspace_root = Path(*parts[: ws_idx + 1])
        if ws_idx + 1 < len(parts):
            org_candidate = Path(*parts[: ws_idx + 2])
            if org_candidate.is_dir() and not (org_candidate / ".git").exists():
                context.org_name = org_candidate.name
                context.org_root = org_candidate

    # Direct workspace root (`~/PROJECTS`)
    if not is_file and search_start.name == "PROJECTS" and not (search_start / ".git").exists():
        context.level = "workspace"
        context.workspace_root = search_start
        return context

    # Direct org-level directory (`~/PROJECTS/<org>` without `.git`)
    if (
        not is_file
        and search_start.parent.name == "PROJECTS"
        and not (search_start / ".git").exists()
    ):
        context.level = "org"
        context.workspace_root = search_start.parent
        context.org_name = search_start.name
        context.org_root = search_start
        return context

    # Walk upward for repository / project root
    current = search_start
    while current != current.parent:
        if current.parent.name == "PROJECTS" and not (current / ".git").exists():
            context.org_name = current.name
            context.org_root = current
            context.workspace_root = current.parent
            break

        is_repo_marker = (current / ".git").exists() or (current / "pyproject.toml").exists()
        is_org_child_project = (
            current.parent.parent.name == "PROJECTS"
            and not current.name.startswith(".")
            and _has_non_git_project_markers(current)
        )

        if is_repo_marker or is_org_child_project:
            context.project_root = current
            context.repo_name = current.name

            if current.parent.parent.name == "PROJECTS":
                context.org_name = current.parent.name
                context.org_root = current.parent
                context.workspace_root = current.parent.parent
            elif current.parent.name == "PROJECTS":
                context.org_name = current.name
                context.workspace_root = current.parent

            context.git_branch, context.is_dirty = _probe_git(current)
            context.archetype, context.capabilities = detect_archetype_and_capabilities(
                current, org_name=context.org_name
            )
            context.subtree = _detect_subtree(search_start, current)

            # Health flags at repo/subtree/file level
            flags: list[str] = []
            if context.is_dirty:
                flags.append("dirty_working_tree")
            if context.git_branch and context.git_branch not in {"main", "master", "HEAD"}:
                flags.append(f"branch:{context.git_branch}")
            if "sphinx_docs" in context.capabilities:
                docs_status = _compute_docs_status(current)
                if docs_status in {"missing", "stale"}:
                    flags.append(f"docs_{docs_status}")
            context.health_flags = tuple(flags)

            context.governing_skills, context.companion_mcp_servers = route_processes(
                archetype=context.archetype,
                capabilities=context.capabilities,
                subtree=context.subtree,
                org_name=context.org_name,
                repo_name=context.repo_name,
            )
            break

        current = current.parent

    # Determine final NodeLevel
    if is_file:
        context.level = "file"
    elif context.project_root is not None:
        context.level = "repo" if search_start == context.project_root else "subtree"
    elif context.org_root is not None and search_start == context.org_root:
        context.level = "org"
    elif context.workspace_root is not None and search_start == context.workspace_root:
        context.level = "workspace"
    else:
        context.level = "filesystem"

    return context
