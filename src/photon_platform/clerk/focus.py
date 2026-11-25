"""Named Human-AI focus bridge persisted atomically in ``~/.local/state/clerk/focus.json``."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import ClerkConfig, default_state_dir
from .context import determine_context

__all__ = [
    "DEFAULT_SLOT",
    "FocusSlot",
    "clear_focus",
    "default_focus_path",
    "get_focus",
    "list_focus_slots",
    "set_focus",
]

DEFAULT_SLOT = "default"


def default_focus_path(config: ClerkConfig | None = None) -> Path:
    """Return the canonical Clerk focus JSON path."""
    if config is not None:
        return config.focus_file_path
    return default_state_dir() / "focus.json"


@dataclass(frozen=True)
class FocusSlot:
    """One pinned Human-AI focus slot inside ``focus.json``."""

    slot: str
    path: str | None
    selected_paths: tuple[str, ...] = ()
    note: str | None = None
    source: str = "cli"
    updated_at: str = ""
    context: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize slot to a JSON-friendly dictionary."""
        return {
            "slot": self.slot,
            "path": self.path,
            "selected_paths": list(self.selected_paths),
            "note": self.note,
            "source": self.source,
            "updated_at": self.updated_at,
            "context": self.context,
        }


def _read_raw_state(target: Path) -> dict[str, Any]:
    """Read and normalize raw ``focus.json`` payload (handling v1 svxiv format cleanly)."""
    if not target.is_file():
        return {"version": 2, "active_slot": DEFAULT_SLOT, "slots": {}}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"version": 2, "active_slot": DEFAULT_SLOT, "slots": {}}

    if not isinstance(data, dict):
        return {"version": 2, "active_slot": DEFAULT_SLOT, "slots": {}}

    # Migrate legacy v1 flat payload seamlessly
    if "slots" not in data or not isinstance(data.get("slots"), dict):
        items = [str(p) for p in data.get("items", []) if isinstance(p, str)]
        primary = data.get("primary") or (items[0] if items else None)
        slots: dict[str, Any] = {}
        if primary or items:
            slots[DEFAULT_SLOT] = {
                "slot": DEFAULT_SLOT,
                "path": str(primary) if primary else None,
                "selected_paths": items,
                "note": data.get("note"),
                "source": str(data.get("source") or "svxiv"),
                "updated_at": str(data.get("updated_at") or ""),
                "context": None,
            }
        return {"version": 2, "active_slot": DEFAULT_SLOT, "slots": slots}

    return {
        "version": 2,
        "active_slot": str(data.get("active_slot") or DEFAULT_SLOT),
        "slots": dict(data["slots"]),
    }


def _write_raw_state(target: Path, state: dict[str, Any]) -> Path:
    """Atomically persist focus state while preserving v1 top-level compatibility fields."""
    target.parent.mkdir(parents=True, exist_ok=True)
    slots: dict[str, Any] = state.get("slots", {})
    active_name = str(state.get("active_slot") or DEFAULT_SLOT)
    active = slots.get(active_name) or slots.get(DEFAULT_SLOT)

    if isinstance(active, dict):
        selected = list(active.get("selected_paths") or [])
        primary = active.get("path") or (selected[0] if selected else None)
        items = selected if selected else ([primary] if primary else [])
        source = str(active.get("source") or "clerk")
        updated_at = str(active.get("updated_at") or datetime.now(tz=UTC).isoformat())
    else:
        primary = None
        items = []
        source = "clerk"
        updated_at = datetime.now(tz=UTC).isoformat()

    payload = {
        "version": 2,
        "active_slot": active_name,
        "source": source,
        "updated_at": updated_at,
        "count": len(items),
        "primary": primary,
        "items": items,
        "slots": slots,
    }
    tmp_path = target.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(target)
    return target


def _slot_from_dict(name: str, data: dict[str, Any]) -> FocusSlot:
    selected = tuple(str(p) for p in (data.get("selected_paths") or []) if isinstance(p, str))
    path = str(data["path"]) if data.get("path") else (selected[0] if selected else None)
    return FocusSlot(
        slot=name,
        path=path,
        selected_paths=selected,
        note=str(data["note"]) if data.get("note") is not None else None,
        source=str(data.get("source") or "clerk"),
        updated_at=str(data.get("updated_at") or ""),
        context=data.get("context") if isinstance(data.get("context"), dict) else None,
    )


def set_focus(
    path: Path | str | None = None,
    *,
    selected_paths: Sequence[Path | str] = (),
    note: str | None = None,
    slot: str = DEFAULT_SLOT,
    source: str = "cli",
    focus_file: Path | None = None,
    include_context: bool = True,
) -> FocusSlot:
    """Pin a directory/file and optional selection into a named Clerk focus slot.

    Args:
        path: Primary focused directory or file path. Defaults to the first
            selected path when omitted.
        selected_paths: Optional ordered list of marked files/items.
        note: Optional human or agent handoff note.
        slot: Named focus slot (defaults to ``"default"``).
        source: Origin surface (``"cli"``, ``"svxiv"``, ``"ui"``, ``"mcp"``).
        focus_file: Optional override destination path.
        include_context: Attach resolved :func:`determine_context` metadata when true.

    Returns:
        The persisted :class:`FocusSlot`.
    """
    target = focus_file or default_focus_path()
    state = _read_raw_state(target)

    norm_selected = tuple(str(Path(p).expanduser().resolve()) for p in selected_paths)
    norm_path = (
        str(Path(path).expanduser().resolve())
        if path is not None
        else (norm_selected[0] if norm_selected else None)
    )

    ctx_dict: dict[str, Any] | None = None
    if include_context and norm_path:
        try:
            ctx_dict = determine_context(Path(norm_path)).to_dict()
        except OSError:
            ctx_dict = None

    now = datetime.now(tz=UTC).isoformat()
    slot_name = slot.strip() or DEFAULT_SLOT
    entry = FocusSlot(
        slot=slot_name,
        path=norm_path,
        selected_paths=norm_selected,
        note=note,
        source=source,
        updated_at=now,
        context=ctx_dict,
    )

    state["active_slot"] = slot_name
    state["slots"][slot_name] = entry.to_dict()
    _write_raw_state(target, state)
    return entry


def get_focus(
    slot: str = DEFAULT_SLOT,
    *,
    focus_file: Path | None = None,
) -> FocusSlot | None:
    """Read a named focus slot from ``focus.json``.

    Args:
        slot: Focus slot name (defaults to ``"default"``).
        focus_file: Optional override focus file path.

    Returns:
        :class:`FocusSlot` if populated, or ``None``.
    """
    target = focus_file or default_focus_path()
    state = _read_raw_state(target)
    slots: dict[str, Any] = state.get("slots", {})
    raw = slots.get(slot)
    if not isinstance(raw, dict):
        return None
    return _slot_from_dict(slot, raw)


def list_focus_slots(*, focus_file: Path | None = None) -> dict[str, FocusSlot]:
    """Return all currently populated focus slots keyed by slot name."""
    target = focus_file or default_focus_path()
    state = _read_raw_state(target)
    slots: dict[str, Any] = state.get("slots", {})
    return {
        name: _slot_from_dict(name, raw)
        for name, raw in sorted(slots.items())
        if isinstance(raw, dict)
    }


def clear_focus(
    slot: str | None = DEFAULT_SLOT,
    *,
    focus_file: Path | None = None,
) -> bool:
    """Clear a single named slot, or all slots when ``slot`` is ``None``.

    Args:
        slot: Slot name to remove, or ``None`` to clear all slots.
        focus_file: Optional override focus file path.

    Returns:
        ``True`` if anything was removed, ``False`` otherwise.
    """
    target = focus_file or default_focus_path()
    state = _read_raw_state(target)
    slots: dict[str, Any] = state.get("slots", {})

    if slot is None:
        had_any = bool(slots)
        state["slots"] = {}
        state["active_slot"] = DEFAULT_SLOT
        _write_raw_state(target, state)
        return had_any

    if slot not in slots:
        return False
    del slots[slot]
    if state.get("active_slot") == slot:
        state["active_slot"] = DEFAULT_SLOT if DEFAULT_SLOT in slots else next(iter(slots), DEFAULT_SLOT)
    _write_raw_state(target, state)
    return True
