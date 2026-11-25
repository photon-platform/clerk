"""Safe, structured filesystem operations for Clerk (Ranger-parity file ops)."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import DEFAULT_IGNORE_DIRS

__all__ = [
    "FlatEntry",
    "FsResult",
    "copy_paths",
    "create_dir",
    "create_file",
    "flatten_tree",
    "move_paths",
    "rename_path",
    "trash_paths",
]


@dataclass(frozen=True)
class FsResult:
    """Structured result for any Clerk filesystem operation."""

    ok: bool
    action: str
    dry_run: bool = False
    affected: tuple[dict[str, str], ...] = ()
    errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Serialize result to a JSON-friendly dictionary."""
        return {
            "ok": self.ok,
            "action": self.action,
            "dry_run": self.dry_run,
            "affected": list(self.affected),
            "errors": list(self.errors),
        }


@dataclass(frozen=True)
class FlatEntry:
    """One file discovered by :func:`flatten_tree`."""

    path: Path
    rel_path: str
    is_dir: bool
    size_bytes: int
    mtime: float

    def to_dict(self) -> dict[str, Any]:
        """Serialize flattened entry to a JSON-friendly dictionary."""
        return {
            "path": str(self.path),
            "rel_path": self.rel_path,
            "name": self.path.name,
            "is_dir": self.is_dir,
            "size_bytes": self.size_bytes,
            "mtime": self.mtime,
        }


def rename_path(
    src: Path | str,
    new_name: str,
    *,
    overwrite: bool = False,
    dry_run: bool = False,
) -> FsResult:
    """Rename a file or directory within its parent directory.

    Args:
        src: Source path to rename.
        new_name: New basename (must not contain path separators).
        overwrite: Allow replacing an existing destination.
        dry_run: Plan the rename without mutating the filesystem.

    Returns:
        Structured :class:`FsResult`.
    """
    source = Path(src).expanduser().resolve()
    if not source.exists():
        return FsResult(ok=False, action="rename", dry_run=dry_run, errors=(f"Not found: {source}",))
    cleaned = new_name.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or cleaned in {".", ".."}:
        return FsResult(
            ok=False,
            action="rename",
            dry_run=dry_run,
            errors=(f"Invalid target name: {new_name!r}",),
        )

    dest = source.parent / cleaned
    if dest == source:
        return FsResult(ok=True, action="rename", dry_run=dry_run, affected=())
    if dest.exists() and not overwrite:
        return FsResult(
            ok=False,
            action="rename",
            dry_run=dry_run,
            errors=(f"Destination already exists: {dest}",),
        )

    if not dry_run:
        if dest.exists() and overwrite:
            if dest.is_dir() and not dest.is_symlink():
                shutil.rmtree(dest)
            else:
                dest.unlink()
        source.rename(dest)

    return FsResult(
        ok=True,
        action="rename",
        dry_run=dry_run,
        affected=({"src": str(source), "dest": str(dest)},),
    )


def copy_paths(
    sources: Sequence[Path | str],
    dest_dir: Path | str,
    *,
    overwrite: bool = False,
    dry_run: bool = False,
) -> FsResult:
    """Copy one or more files/directories into ``dest_dir``.

    Args:
        sources: Paths to copy.
        dest_dir: Target destination directory.
        overwrite: Allow overwriting existing entries in ``dest_dir``.
        dry_run: Plan without copying.

    Returns:
        Structured :class:`FsResult`.
    """
    target_dir = Path(dest_dir).expanduser().resolve()
    if not target_dir.is_dir():
        return FsResult(
            ok=False,
            action="copy",
            dry_run=dry_run,
            errors=(f"Destination directory does not exist: {target_dir}",),
        )

    affected: list[dict[str, str]] = []
    errors: list[str] = []

    for raw in sources:
        src = Path(raw).expanduser().resolve()
        if not src.exists():
            errors.append(f"Source not found: {src}")
            continue
        dest = target_dir / src.name
        if dest == src:
            errors.append(f"Source and destination are identical: {src}")
            continue
        if src.is_dir() and target_dir.is_relative_to(src):
            errors.append(f"Cannot copy directory into itself: {src} -> {target_dir}")
            continue
        if dest.exists() and not overwrite:
            errors.append(f"Destination already exists: {dest}")
            continue

        if not dry_run:
            try:
                if src.is_dir() and not src.is_symlink():
                    shutil.copytree(src, dest, dirs_exist_ok=overwrite, symlinks=True)
                else:
                    shutil.copy2(src, dest, follow_symlinks=False)
            except OSError as exc:
                errors.append(f"Failed copying {src}: {exc}")
                continue
        affected.append({"src": str(src), "dest": str(dest)})

    return FsResult(
        ok=len(errors) == 0,
        action="copy",
        dry_run=dry_run,
        affected=tuple(affected),
        errors=tuple(errors),
    )


def move_paths(
    sources: Sequence[Path | str],
    dest_dir: Path | str,
    *,
    overwrite: bool = False,
    dry_run: bool = False,
) -> FsResult:
    """Move one or more files/directories into ``dest_dir``.

    Args:
        sources: Paths to move.
        dest_dir: Target destination directory.
        overwrite: Allow replacing existing destinations.
        dry_run: Plan without moving.

    Returns:
        Structured :class:`FsResult`.
    """
    target_dir = Path(dest_dir).expanduser().resolve()
    if not target_dir.is_dir():
        return FsResult(
            ok=False,
            action="move",
            dry_run=dry_run,
            errors=(f"Destination directory does not exist: {target_dir}",),
        )

    affected: list[dict[str, str]] = []
    errors: list[str] = []

    for raw in sources:
        src = Path(raw).expanduser().resolve()
        if not src.exists():
            errors.append(f"Source not found: {src}")
            continue
        dest = target_dir / src.name
        if dest == src:
            continue
        if src.is_dir() and target_dir.is_relative_to(src):
            errors.append(f"Cannot move directory into itself: {src} -> {target_dir}")
            continue
        if dest.exists() and not overwrite:
            errors.append(f"Destination already exists: {dest}")
            continue

        if not dry_run:
            try:
                if dest.exists() and overwrite:
                    if dest.is_dir() and not dest.is_symlink():
                        shutil.rmtree(dest)
                    else:
                        dest.unlink()
                shutil.move(str(src), str(dest))
            except OSError as exc:
                errors.append(f"Failed moving {src}: {exc}")
                continue
        affected.append({"src": str(src), "dest": str(dest)})

    return FsResult(
        ok=len(errors) == 0,
        action="move",
        dry_run=dry_run,
        affected=tuple(affected),
        errors=tuple(errors),
    )


def create_dir(
    parent: Path | str,
    name: str,
    *,
    dry_run: bool = False,
) -> FsResult:
    """Create a directory (or nested relative path) under ``parent``."""
    base = Path(parent).expanduser().resolve()
    cleaned = name.strip().strip("/")
    if not cleaned or ".." in Path(cleaned).parts:
        return FsResult(
            ok=False,
            action="mkdir",
            dry_run=dry_run,
            errors=(f"Invalid directory name: {name!r}",),
        )
    dest = (base / cleaned).resolve()
    if not dest.is_relative_to(base):
        return FsResult(
            ok=False,
            action="mkdir",
            dry_run=dry_run,
            errors=(f"Target escapes parent directory: {dest}",),
        )
    if not dry_run:
        dest.mkdir(parents=True, exist_ok=True)
    return FsResult(ok=True, action="mkdir", dry_run=dry_run, affected=({"dest": str(dest)},))


def create_file(
    parent: Path | str,
    name: str,
    *,
    content: str = "",
    overwrite: bool = False,
    dry_run: bool = False,
) -> FsResult:
    """Create a new file under ``parent``."""
    base = Path(parent).expanduser().resolve()
    cleaned = name.strip().strip("/")
    if not cleaned or ".." in Path(cleaned).parts:
        return FsResult(
            ok=False,
            action="touch",
            dry_run=dry_run,
            errors=(f"Invalid file name: {name!r}",),
        )
    dest = (base / cleaned).resolve()
    if not dest.is_relative_to(base):
        return FsResult(
            ok=False,
            action="touch",
            dry_run=dry_run,
            errors=(f"Target escapes parent directory: {dest}",),
        )
    if dest.exists() and not overwrite:
        return FsResult(
            ok=False,
            action="touch",
            dry_run=dry_run,
            errors=(f"File already exists: {dest}",),
        )
    if not dry_run:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    return FsResult(ok=True, action="touch", dry_run=dry_run, affected=({"dest": str(dest)},))


def trash_paths(
    sources: Sequence[Path | str],
    *,
    dry_run: bool = False,
    trash_cmd: Sequence[str] | None = None,
) -> FsResult:
    """Safely send paths to the desktop trash via ``gio trash`` (never ``rm -rf``).

    Args:
        sources: Paths to trash.
        dry_run: Preview which paths would be trashed without modifying disk.
        trash_cmd: Optional command override (defaults to ``("gio", "trash")``).

    Returns:
        Structured :class:`FsResult`.
    """
    cmd_prefix = tuple(trash_cmd) if trash_cmd is not None else ("gio", "trash")
    resolved_paths: list[Path] = []
    errors: list[str] = []

    for raw in sources:
        p = Path(raw).expanduser().resolve()
        if not p.exists() and not p.is_symlink():
            errors.append(f"Path not found: {p}")
            continue
        resolved_paths.append(p)

    if errors and not resolved_paths:
        return FsResult(ok=False, action="trash", dry_run=dry_run, errors=tuple(errors))

    affected = tuple({"src": str(p)} for p in resolved_paths)
    if dry_run or not resolved_paths:
        return FsResult(
            ok=len(errors) == 0,
            action="trash",
            dry_run=dry_run,
            affected=affected,
            errors=tuple(errors),
        )

    if shutil.which(cmd_prefix[0]) is None:
        return FsResult(
            ok=False,
            action="trash",
            dry_run=False,
            errors=(f"Trash command not found on PATH: {cmd_prefix[0]}",),
        )

    proc = subprocess.run(
        [*cmd_prefix, *(str(p) for p in resolved_paths)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
        errors.append(msg)
        return FsResult(ok=False, action="trash", dry_run=False, errors=tuple(errors))

    return FsResult(
        ok=len(errors) == 0,
        action="trash",
        dry_run=False,
        affected=affected,
        errors=tuple(errors),
    )


def flatten_tree(
    root: Path | str,
    *,
    include_hidden: bool = False,
    max_depth: int | None = None,
    ignore_dirs: frozenset[str] = DEFAULT_IGNORE_DIRS,
    limit: int | None = None,
) -> list[FlatEntry]:
    """Recursively flatten files under ``root`` (Ranger ``z_`` / ``flat -1`` parity).

    Args:
        root: Directory to flatten.
        include_hidden: Include dot-prefixed entries when true.
        max_depth: Optional maximum directory depth (``1`` = immediate children).
        ignore_dirs: Directory names pruned during traversal.
        limit: Optional cap on returned entries.

    Returns:
        Naturally sorted list of :class:`FlatEntry` objects.
    """
    base = Path(root).expanduser().resolve()
    if not base.is_dir():
        return []

    base_prefix = str(base).rstrip(os.sep) + os.sep
    entries: list[FlatEntry] = []
    stack: list[tuple[Path, int]] = [(base, 0)]

    while stack:
        current, depth = stack.pop()
        subdirs: list[Path] = []
        try:
            with os.scandir(current) as it:
                for entry in it:
                    name = entry.name
                    if not include_hidden and name.startswith("."):
                        continue
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_dir:
                        if name in ignore_dirs:
                            continue
                        if max_depth is None or depth + 1 < max_depth:
                            subdirs.append(Path(entry.path))
                    else:
                        try:
                            st = entry.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        full = Path(entry.path)
                        rel = str(full)[len(base_prefix) :] if str(full).startswith(base_prefix) else name
                        entries.append(
                            FlatEntry(
                                path=full,
                                rel_path=rel,
                                is_dir=False,
                                size_bytes=st.st_size,
                                mtime=st.st_mtime,
                            )
                        )
                        if limit is not None and len(entries) >= limit:
                            entries.sort(key=lambda e: e.rel_path.casefold())
                            return entries
        except OSError:
            continue

        if subdirs:
            subdirs.sort(key=lambda p: p.name.casefold(), reverse=True)
            for sub in subdirs:
                stack.append((sub, depth + 1))

    entries.sort(key=lambda e: e.rel_path.casefold())
    return entries
