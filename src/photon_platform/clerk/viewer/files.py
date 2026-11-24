"""High-speed media file discovery, stdin parsing, and repo CSS detection."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TextIO

from .models import (
    RASTER_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
    SVG_EXTENSIONS,
    MediaItem,
    MediaKind,
)

SKIP_DIRS: frozenset[str] = frozenset(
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
    }
)

_PAIRED_RASTER_EXTS: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".webp")
_NATURAL_SPLIT_RE = re.compile(r"(\d+)")


def _natural_key(text: str) -> tuple[tuple[int, int | str], ...]:
    """Build a natural sort key so ``x-00002`` precedes ``x-00010``."""
    parts = _NATURAL_SPLIT_RE.split(text.casefold())
    return tuple((0, int(p)) if p.isdigit() else (1, p) for p in parts if p)


def classify_extension(path: Path) -> MediaKind | None:
    """Classify a file path by supported media extension.

    Args:
        path: Filesystem path to inspect.

    Returns:
        ``"svg"``, ``"raster"``, or ``None`` if unsupported.
    """
    ext = path.suffix.lower()
    if ext in SVG_EXTENSIONS:
        return "svg"
    if ext in RASTER_EXTENSIONS:
        return "raster"
    return None


def find_paired_raster(svg_path: Path) -> Path | None:
    """Locate a sibling raster image matching an SVG's stem (e.g. facsimile PNG).

    Checks the SVG's own directory first, then falls back to the mirrored
    ``resources/`` directory for PHOTON/GEOMETOR Book Codex ``docsrc/`` layouts.

    Args:
        svg_path: Path to an ``.svg`` or ``.svgz`` file.

    Returns:
        Matching sibling raster :class:`Path`, or ``None`` if none exists.
    """
    dirs = [svg_path.parent]
    parts = svg_path.parent.parts
    if "docsrc" in parts:
        idx = len(parts) - 1 - parts[::-1].index("docsrc")
        mirror = Path(*parts[:idx], "resources", *parts[idx + 1 :])
        if mirror.is_dir():
            dirs.append(mirror)

    stem = svg_path.stem
    for directory in dirs:
        for ext in _PAIRED_RASTER_EXTS:
            candidate = directory / f"{stem}{ext}"
            if candidate.is_file():
                return candidate
    return None


def find_repo_css(
    item_path: Path,
    *,
    cache: dict[Path, Path | None] | None = None,
) -> Path | None:
    """Walk upward from ``item_path`` to discover repo-local ``custom.css``.

    Looks for ``docsrc/_static/css/custom.css`` or ``_static/css/custom.css``
    up to the nearest repository boundary (``.git``) or filesystem root.

    Args:
        item_path: File or directory path inside a repository.
        cache: Optional directory-to-CSS cache to avoid repeated stat calls.

    Returns:
        Path to discovered ``custom.css``, or ``None``.
    """
    start_dir = item_path if item_path.is_dir() else item_path.parent
    if cache is not None and start_dir in cache:
        return cache[start_dir]

    visited: list[Path] = []
    found: Path | None = None
    current = start_dir

    while True:
        if cache is not None and current in cache:
            found = cache[current]
            break
        visited.append(current)

        for rel in ("docsrc/_static/css/custom.css", "_static/css/custom.css"):
            candidate = current / rel
            if candidate.is_file():
                found = candidate
                break
        if found is not None:
            break

        # Stop ascending at repository root
        if (current / ".git").exists():
            break

        parent = current.parent
        if parent == current:
            break
        current = parent

    if cache is not None:
        for directory in visited:
            cache[directory] = found

    return found


def parse_stdin_paths(stream: TextIO) -> list[str]:
    """Parse newline-delimited (or NUL-delimited) file paths from a stream.

    Args:
        stream: Readable text stream (typically ``sys.stdin``).

    Returns:
        Ordered list of stripped non-empty path strings.
    """
    raw = stream.read()
    if not raw:
        return []
    delimiter = "\0" if "\0" in raw else "\n"
    return [line.strip() for line in raw.split(delimiter) if line.strip()]


def _scan_directory(
    directory: Path,
    *,
    recursive: bool,
    repo_css_cache: dict[Path, Path | None],
) -> list[tuple[Path, int, MediaKind, Path | None, Path | None]]:
    """Scan a resolved directory via ``os.scandir`` with minimal syscalls.

    Resolves paired sibling rasters from the in-memory directory listing and
    propagates cached ``custom.css`` lookups down leaf subdirectories.
    """
    root = directory.resolve()
    # Prime root directory's repo_css lookup once
    find_repo_css(root, cache=repo_css_cache)

    discovered: list[tuple[Path, int, MediaKind, Path | None, Path | None]] = []
    stack: list[Path] = [root]

    while stack:
        current = stack.pop()
        subdirs: list[Path] = []
        files_here: list[tuple[str, Path, int, MediaKind]] = []
        raster_by_name: dict[str, Path] = {}
        has_css_boundary = False

        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    name = entry.name
                    if name in (".git", "docsrc", "_static"):
                        has_css_boundary = True
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if recursive and name not in SKIP_DIRS:
                                subdirs.append(Path(entry.path))
                            continue
                        if not entry.is_file(follow_symlinks=True):
                            continue
                    except OSError:
                        continue

                    dot_idx = name.rfind(".")
                    if dot_idx < 0:
                        continue
                    ext = name[dot_idx:].lower()
                    if ext not in SUPPORTED_EXTENSIONS:
                        continue

                    kind: MediaKind = "svg" if ext in SVG_EXTENSIONS else "raster"
                    try:
                        size = entry.stat(follow_symlinks=True).st_size
                    except OSError:
                        size = 0
                    fpath = Path(entry.path).resolve() if entry.is_symlink() else Path(entry.path)
                    files_here.append((name, fpath, size, kind))
                    if kind == "raster":
                        raster_by_name[name] = fpath
        except OSError:
            continue

        # Propagate repo_css downward without extra stat() calls in leaf dirs
        if not has_css_boundary and current.parent in repo_css_cache:
            dir_repo_css = repo_css_cache[current.parent]
            repo_css_cache[current] = dir_repo_css
        else:
            dir_repo_css = find_repo_css(current, cache=repo_css_cache)

        if files_here:
            files_here.sort(key=lambda item: _natural_key(item[0]))
            in_docsrc = "docsrc" in current.parts
            mirror_dir: Path | None = None
            if in_docsrc:
                parts = current.parts
                idx = len(parts) - 1 - parts[::-1].index("docsrc")
                cand_mirror = Path(*parts[:idx], "resources", *parts[idx + 1 :])
                if cand_mirror.is_dir():
                    mirror_dir = cand_mirror

            for name, fpath, size, kind in files_here:
                paired: Path | None = None
                if kind == "svg":
                    stem = name[: name.rfind(".")]
                    for ext in _PAIRED_RASTER_EXTS:
                        paired = raster_by_name.get(f"{stem}{ext}")
                        if paired is not None:
                            break
                    if paired is None and mirror_dir is not None:
                        for ext in _PAIRED_RASTER_EXTS:
                            cand = mirror_dir / f"{stem}{ext}"
                            if cand.is_file():
                                paired = cand
                                break
                discovered.append((fpath, size, kind, paired, dir_repo_css if kind == "svg" else None))

        if subdirs:
            subdirs.sort(key=lambda d: _natural_key(d.name), reverse=True)
            stack.extend(subdirs)

    return discovered


def _compute_display_rel(path: Path, cwd_prefix: str) -> str:
    """Compute a concise display path relative to ``cwd_prefix`` quickly."""
    raw = str(path)
    if raw.startswith(cwd_prefix):
        return raw[len(cwd_prefix) :]
    return raw


def discover_items(
    paths: Sequence[str] = (),
    *,
    recursive: bool = False,
    from_stdin: bool = False,
    stdin_stream: TextIO | None = None,
    base_dir: Path | None = None,
) -> list[MediaItem]:
    """Discover and index supported SVG and raster media files.

    Preserves explicit file ordering from ``argv`` and ``stdin``, naturally
    sorts directory scans, skips VCS/build directories during recursive
    traversal, and deduplicates resolved paths.

    Args:
        paths: Positional CLI file/directory arguments (``"-"`` triggers stdin).
        recursive: Whether to descend recursively into directories.
        from_stdin: Read additional newline-delimited paths from ``stdin_stream``.
        stdin_stream: Stream to read when ``from_stdin`` or ``"-"`` is active.
        base_dir: Base working directory for relative display names.

    Returns:
        Indexed list of :class:`MediaItem` entries.
    """
    cwd = (base_dir or Path.cwd()).resolve()
    cwd_prefix = str(cwd).rstrip(os.sep) + os.sep
    raw_inputs: list[str] = []
    use_stdin = from_stdin

    for token in paths:
        if token == "-":
            use_stdin = True
        else:
            raw_inputs.append(token)

    if use_stdin and stdin_stream is not None:
        raw_inputs.extend(parse_stdin_paths(stdin_stream))

    if not raw_inputs and not use_stdin:
        raw_inputs = [str(cwd)]

    seen: set[Path] = set()
    items: list[MediaItem] = []
    repo_css_cache: dict[Path, Path | None] = {}

    def _append_resolved(
        resolved: Path,
        size: int,
        kind: MediaKind,
        paired: Path | None,
        repo_css: Path | None,
    ) -> None:
        if resolved in seen:
            return
        seen.add(resolved)
        items.append(
            MediaItem(
                index=len(items),
                path=resolved,
                kind=kind,
                size_bytes=size,
                paired_raster=paired,
                repo_css=repo_css,
                display_rel=_compute_display_rel(resolved, cwd_prefix),
            )
        )

    for raw in raw_inputs:
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            candidate = cwd / candidate
        if not candidate.exists():
            continue

        if candidate.is_dir():
            for found_path, size, kind, paired, repo_css in _scan_directory(
                candidate,
                recursive=recursive,
                repo_css_cache=repo_css_cache,
            ):
                _append_resolved(found_path, size, kind, paired, repo_css)
        elif candidate.is_file():
            kind = classify_extension(candidate)
            if kind is None:
                continue
            try:
                resolved = candidate.resolve()
                size = resolved.stat().st_size
            except OSError:
                continue
            paired = find_paired_raster(resolved) if kind == "svg" else None
            repo_css = find_repo_css(resolved, cache=repo_css_cache) if kind == "svg" else None
            _append_resolved(resolved, size, kind, paired, repo_css)

    return items


def build_items_from_paths(
    resolved_paths: Iterable[str | Path],
    *,
    base_dir: Path | None = None,
) -> list[MediaItem]:
    """Construct indexed :class:`MediaItem` objects from pre-resolved paths.

    Useful for the warm daemon receiving an already-expanded item list.

    Args:
        resolved_paths: Iterable of file paths.
        base_dir: Base directory for relative display strings.

    Returns:
        Indexed list of :class:`MediaItem` objects.
    """
    cwd = (base_dir or Path.cwd()).resolve()
    cwd_prefix = str(cwd).rstrip(os.sep) + os.sep
    items: list[MediaItem] = []
    seen: set[Path] = set()
    repo_css_cache: dict[Path, Path | None] = {}

    for raw in resolved_paths:
        path = Path(raw).expanduser().resolve()
        if path in seen or not path.is_file():
            continue
        kind = classify_extension(path)
        if kind is None:
            continue
        seen.add(path)
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        items.append(
            MediaItem(
                index=len(items),
                path=path,
                kind=kind,
                size_bytes=size,
                paired_raster=find_paired_raster(path) if kind == "svg" else None,
                repo_css=find_repo_css(path, cache=repo_css_cache) if kind == "svg" else None,
                display_rel=_compute_display_rel(path, cwd_prefix),
            )
        )

    return items


__all__ = [
    "SKIP_DIRS",
    "build_items_from_paths",
    "classify_extension",
    "discover_items",
    "find_paired_raster",
    "find_repo_css",
    "parse_stdin_paths",
]
