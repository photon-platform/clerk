"""Typed Pydantic request models powering FastAPI validation and ``/docs`` OpenAPI schema."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

__all__ = [
    "ClipboardSetRequest",
    "FocusSetRequest",
    "FsCreateRequest",
    "FsRenameRequest",
    "FsTransferRequest",
    "FsTrashRequest",
    "OpenExternalRequest",
    "RunActionRequest",
]


class RunActionRequest(BaseModel):
    """Execute a registered Clerk action at ``path``."""

    path: str = Field(..., description="Target directory or file path.")
    action_id: str = Field(..., description="Registered action ID (e.g. 'publish.build').")
    params: dict[str, Any] = Field(default_factory=dict, description="Action parameters.")
    dry_run: bool = Field(default=False, description="Plan action without mutating disk.")


class FocusSetRequest(BaseModel):
    """Pin a directory/file and optional selection into a named Human-AI focus slot."""

    path: str = Field(..., description="Primary path to focus.")
    selected_paths: list[str] = Field(default_factory=list, description="Marked item paths.")
    note: str | None = Field(default=None, description="Optional handoff note.")
    slot: str = Field(default="default", description="Named focus slot.")
    source: str = Field(default="ui", description="Origin surface.")


class ClipboardSetRequest(BaseModel):
    """Store yanked (copy) or cut (move) paths shared across tabs and windows."""

    mode: Literal["copy", "cut", "clear"] = Field(..., description="Clipboard transfer mode.")
    paths: list[str] = Field(default_factory=list, description="Source file/dir paths.")


class FsRenameRequest(BaseModel):
    """Rename a file or directory within its parent."""

    src: str
    new_name: str
    overwrite: bool = False
    dry_run: bool = False


class FsTransferRequest(BaseModel):
    """Copy or move one or more paths into ``dest_dir``."""

    sources: list[str]
    dest_dir: str
    overwrite: bool = False
    dry_run: bool = False


class FsCreateRequest(BaseModel):
    """Create a directory or file under ``parent``."""

    parent: str
    name: str
    content: str = ""
    overwrite: bool = False
    dry_run: bool = False


class FsTrashRequest(BaseModel):
    """Send paths safely to desktop trash via ``gio trash``."""

    paths: list[str]
    dry_run: bool = False


class OpenExternalRequest(BaseModel):
    """Launch an external desktop tool (opener, editor, svxiv, mpv, or terminal)."""

    path: str
    mode: Literal["default", "editor", "terminal", "svxiv", "mpv"] = "default"
    paths: list[str] = Field(default_factory=list)
