"""Fast recursive media aggregation (SVGs, images, videos, audio, docs) and visual runners."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .config import DEFAULT_IGNORE_DIRS

__all__ = [
    "MEDIA_KINDS",
    "MEDIA_PRESETS",
    "MediaEntry",
    "MediaKind",
    "MediaQueryResult",
    "open_in_mpv",
    "open_in_svxiv",
    "query_media",
]

MediaKind = Literal["images", "svgs", "rasters", "videos", "audio", "docs", "all"]

MEDIA_KINDS: tuple[str, ...] = ("images", "svgs", "rasters", "videos", "audio", "docs", "all")
MEDIA_PRESETS: tuple[str, ...] = ("all", "folios", "plates", "vectors", "social", "medallions")

_SVG_EXTS = frozenset({".svg", ".svgz"})
_RASTER_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".tif", ".tiff"})
_IMAGE_EXTS = _SVG_EXTS | _RASTER_EXTS
_VIDEO_EXTS = frozenset({".mp4", ".mkv", ".mov", ".webm", ".avi"})
_AUDIO_EXTS = frozenset({".wav", ".flac", ".ogg", ".mp3", ".m4a", ".opus"})
_DOC_EXTS = frozenset({".rst", ".md", ".pdf"})

_KIND_EXTS: dict[str, frozenset[str]] = {
    "images": _IMAGE_EXTS,
    "svgs": _SVG_EXTS,
    "rasters": _RASTER_EXTS,
    "videos": _VIDEO_EXTS,
    "audio": _AUDIO_EXTS,
    "docs": _DOC_EXTS,
    "all": _IMAGE_EXTS | _VIDEO_EXTS | _AUDIO_EXTS | _DOC_EXTS,
}

_FOLIO_RE = re.compile(r"^\d{3,4}\.(png|jpg|jpeg|webp)$", re.IGNORECASE)
_PLATE_RE = re.compile(r"^\d{3,4}\.g\d+\.(png|jpg|jpeg|webp|svg)$", re.IGNORECASE)
_NATURAL_RE = re.compile(r"(\d+)")


def _natural_key(text: str) -> tuple[tuple[int, int | str], ...]:
    parts = _NATURAL_RE.split(text.casefold())
    return tuple((0, int(p)) if p.isdigit() else (1, p) for p in parts if p)


def _classify_media_type(ext: str) -> str:
    if ext in _SVG_EXTS:
        return "svg"
    if ext in _RASTER_EXTS:
        return "raster"
    if ext in _VIDEO_EXTS:
        return "video"
    if ext in _AUDIO_EXTS:
        return "audio"
    if ext in _DOC_EXTS:
        return "doc"
    return "other"


def _matches_preset(name: str, rel_path: str, ext: str, preset: str | None) -> bool:
    if not preset or preset == "all":
        return True
    if preset == "folios":
        return bool(_FOLIO_RE.match(name))
    if preset == "plates":
        return bool(_PLATE_RE.match(name))
    if preset == "vectors":
        return ext in _SVG_EXTS
    if preset == "social":
        norm = rel_path.replace("\\", "/")
        return "/social/" in f"/{norm}"
    if preset == "medallions":
        return name.lower() == "medallion.svg"
    return True


def _matches_pattern(name: str, rel_path: str, pattern: str | None) -> bool:
    if not pattern:
        return True
    pat = pattern.strip().casefold()
    if not pat:
        return True
    if any(ch in pat for ch in "*?[]"):
        return fnmatch.fnmatch(name.casefold(), pat) or fnmatch.fnmatch(rel_path.casefold(), pat)
    return pat in rel_path.casefold() or pat in name.casefold()


@dataclass(frozen=True)
class MediaEntry:
    """One media asset discovered by :func:`query_media`."""

    path: Path
    rel_path: str
    media_type: str
    size_bytes: int
    mtime: float
    exif: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize media entry to a JSON-friendly dictionary."""
        out: dict[str, Any] = {
            "path": str(self.path),
            "rel_path": self.rel_path,
            "name": self.path.name,
            "media_type": self.media_type,
            "size_bytes": self.size_bytes,
            "mtime": self.mtime,
        }
        if self.exif is not None:
            out["exif"] = self.exif
        return out


@dataclass(frozen=True)
class MediaQueryResult:
    """Structured inventory returned by :func:`query_media`."""

    root: Path
    kind: str
    preset: str | None
    pattern: str | None
    recursive: bool
    total_matched: int
    truncated: bool
    items: tuple[MediaEntry, ...]
    counts_by_type: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        """Serialize query result to a JSON-friendly dictionary."""
        return {
            "root": str(self.root),
            "kind": self.kind,
            "preset": self.preset,
            "pattern": self.pattern,
            "recursive": self.recursive,
            "total_matched": self.total_matched,
            "truncated": self.truncated,
            "counts_by_type": dict(self.counts_by_type),
            "items": [item.to_dict() for item in self.items],
        }


def _read_exif_batch(paths: Sequence[Path]) -> dict[str, dict[str, Any]]:
    """Read compact EXIF/dimension metadata via ``exiftool -j`` if installed."""
    if not paths or shutil.which("exiftool") is None:
        return {}
    tags = [
        "-ImageWidth",
        "-ImageHeight",
        "-Duration",
        "-DateTimeOriginal",
        "-Title",
        "-Description",
        "-Rating",
        "-Creator",
    ]
    try:
        proc = subprocess.run(
            ["exiftool", "-j", "-q", "-q", *tags, *(str(p) for p in paths)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {}
        records = json.loads(proc.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return {}

    out: dict[str, dict[str, Any]] = {}
    if isinstance(records, list):
        for rec in records:
            if not isinstance(rec, dict) or "SourceFile" not in rec:
                continue
            src = str(Path(rec["SourceFile"]).resolve())
            clean = {k: v for k, v in rec.items() if k != "SourceFile"}
            out[src] = clean
    return out


def query_media(
    root: Path | str,
    *,
    kind: str = "images",
    preset: str | None = None,
    pattern: str | None = None,
    recursive: bool = True,
    include_hidden: bool = False,
    include_exif: bool = False,
    ignore_dirs: frozenset[str] = DEFAULT_IGNORE_DIRS,
    limit: int | None = None,
) -> MediaQueryResult:
    """Recursively index media and SVG files under ``root``.

    Args:
        root: Directory or single file path to scan.
        kind: Media category (``images``, ``svgs``, ``rasters``, ``videos``,
            ``audio``, ``docs``, ``all``).
        preset: Optional domain preset (``all``, ``folios``, ``plates``,
            ``vectors``, ``social``, ``medallions``).
        pattern: Optional substring or glob filter on relative path/filename.
        recursive: Descend recursively into subdirectories when true.
        include_hidden: Include dot-prefixed directories/files when true.
        include_exif: Enrich returned items with ``exiftool`` metadata when available.
        ignore_dirs: Directory names pruned during recursive scans.
        limit: Optional maximum number of items returned in ``items``.

    Returns:
        Structured :class:`MediaQueryResult`.
    """
    base = Path(root).expanduser().resolve()
    allowed_exts = _KIND_EXTS.get(kind, _IMAGE_EXTS)
    entries: list[MediaEntry] = []
    counts: dict[str, int] = {}

    if base.is_file():
        ext = base.suffix.lower()
        if (
            ext in allowed_exts
            and _matches_preset(base.name, base.name, ext, preset)
            and _matches_pattern(base.name, base.name, pattern)
        ):
            st = base.stat()
            mtype = _classify_media_type(ext)
            counts[mtype] = 1
            entries.append(
                MediaEntry(
                    path=base,
                    rel_path=base.name,
                    media_type=mtype,
                    size_bytes=st.st_size,
                    mtime=st.st_mtime,
                )
            )
    elif base.is_dir():
        base_prefix = str(base).rstrip(os.sep) + os.sep
        stack: list[Path] = [base]
        while stack:
            current = stack.pop()
            subdirs: list[Path] = []
            try:
                with os.scandir(current) as it:
                    for dirent in it:
                        name = dirent.name
                        if not include_hidden and name.startswith("."):
                            continue
                        try:
                            is_dir = dirent.is_dir(follow_symlinks=False)
                        except OSError:
                            continue
                        if is_dir:
                            if recursive and name not in ignore_dirs:
                                subdirs.append(Path(dirent.path))
                            continue

                        dot = name.rfind(".")
                        if dot == -1:
                            continue
                        ext = name[dot:].lower()
                        if ext not in allowed_exts:
                            continue

                        full_str = dirent.path
                        rel = (
                            full_str[len(base_prefix) :]
                            if full_str.startswith(base_prefix)
                            else name
                        )
                        if not _matches_preset(name, rel, ext, preset):
                            continue
                        if not _matches_pattern(name, rel, pattern):
                            continue
                        try:
                            st = dirent.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        mtype = _classify_media_type(ext)
                        counts[mtype] = counts.get(mtype, 0) + 1
                        entries.append(
                            MediaEntry(
                                path=Path(full_str),
                                rel_path=rel,
                                media_type=mtype,
                                size_bytes=st.st_size,
                                mtime=st.st_mtime,
                            )
                        )
            except OSError:
                continue

            if subdirs:
                subdirs.sort(key=lambda d: _natural_key(d.name), reverse=True)
                stack.extend(subdirs)

    entries.sort(key=lambda e: _natural_key(e.rel_path))
    total = len(entries)
    truncated = limit is not None and total > limit
    sliced = entries[:limit] if limit is not None else entries

    if include_exif and sliced:
        exif_map = _read_exif_batch([e.path for e in sliced])
        if exif_map:
            sliced = [
                MediaEntry(
                    path=e.path,
                    rel_path=e.rel_path,
                    media_type=e.media_type,
                    size_bytes=e.size_bytes,
                    mtime=e.mtime,
                    exif=exif_map.get(str(e.path)),
                )
                for e in sliced
            ]

    return MediaQueryResult(
        root=base,
        kind=kind,
        preset=preset,
        pattern=pattern,
        recursive=recursive,
        total_matched=total,
        truncated=truncated,
        items=tuple(sliced),
        counts_by_type=counts,
    )


def open_in_svxiv(
    paths: Sequence[Path | str],
    *,
    thumbnail: bool = True,
    output_marked: bool = False,
    extra_args: Sequence[str] = (),
) -> list[Path]:
    """Open media paths in ``svxiv`` via stdin, optionally returning marked paths.

    Args:
        paths: Ordered list of SVG/image paths.
        thumbnail: Start ``svxiv`` in virtualized thumbnail grid mode (``-t``).
        output_marked: Request marked paths on stdout (``-o``) and return them.
        extra_args: Additional CLI flags forwarded to ``svxiv``.

    Returns:
        List of marked :class:`Path` items when ``output_marked`` is true,
        otherwise an empty list.
    """
    if not paths:
        return []
    svxiv_bin = shutil.which("svxiv") or str(Path.home() / ".local" / "bin" / "svxiv")
    cmd = [svxiv_bin, "-i"]
    if thumbnail:
        cmd.append("-t")
    if output_marked:
        cmd.append("-o")
    cmd.extend(extra_args)

    stdin_text = "\n".join(str(Path(p).expanduser().resolve()) for p in paths) + "\n"
    proc = subprocess.run(
        cmd,
        input=stdin_text,
        text=True,
        capture_output=output_marked,
        check=False,
    )
    if not output_marked:
        return []
    return [Path(line.strip()) for line in proc.stdout.splitlines() if line.strip()]


def open_in_mpv(
    paths: Sequence[Path | str],
    *,
    extra_args: Sequence[str] = (),
) -> int:
    """Open video or audio paths as a playlist in ``mpv``.

    Args:
        paths: Ordered list of video/audio file paths.
        extra_args: Additional flags forwarded to ``mpv``.

    Returns:
        ``mpv`` process exit code.
    """
    if not paths:
        return 0
    mpv_bin = shutil.which("mpv") or "mpv"
    cmd = [mpv_bin, "--force-window=yes", "--player-operation-mode=pseudo-gui", *extra_args, "--playlist=-"]
    stdin_text = "\n".join(str(Path(p).expanduser().resolve()) for p in paths) + "\n"
    proc = subprocess.run(cmd, input=stdin_text, text=True, check=False)
    return proc.returncode
