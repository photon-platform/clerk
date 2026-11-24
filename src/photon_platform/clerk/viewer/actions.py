"""Clerk focus pinning and ``sxiv``-compatible external key-handler integration."""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path


def default_focus_file() -> Path:
    """Return the canonical Clerk AI focus file path (``~/.local/state/clerk/focus.json``)."""
    state_home = os.environ.get("XDG_STATE_HOME")
    base = Path(state_home) if state_home else Path.home() / ".local" / "state"
    return base / "clerk" / "focus.json"


def write_focus_pins(
    paths: Sequence[Path | str],
    *,
    focus_file: Path | None = None,
) -> Path:
    """Atomically write pinned media item paths to Clerk's ``focus.json``.

    Args:
        paths: Ordered media item paths to pin (typically marked items or current item).
        focus_file: Optional override destination (defaults to ``~/.local/state/clerk/focus.json``).

    Returns:
        Path to the written focus JSON file.
    """
    target = focus_file or default_focus_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    normalized = [str(Path(p).expanduser().resolve()) for p in paths]

    payload = {
        "source": "svxiv",
        "updated_at": datetime.now(tz=UTC).isoformat(),
        "count": len(normalized),
        "primary": normalized[0] if normalized else None,
        "items": normalized,
    }

    tmp_path = target.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(target)
    return target


def find_key_handler(config_home: Path | None = None) -> Path | None:
    """Locate an executable ``svxiv`` or fallback ``sxiv`` key-handler script.

    Searches ``$XDG_CONFIG_HOME/svxiv/exec/key-handler`` first, then falls back to
    ``$XDG_CONFIG_HOME/sxiv/exec/key-handler``.

    Args:
        config_home: Optional XDG config base directory override.

    Returns:
        Path to the executable key-handler script, or ``None`` if absent.
    """
    if config_home is None:
        env_cfg = os.environ.get("XDG_CONFIG_HOME")
        config_home = Path(env_cfg) if env_cfg else Path.home() / ".config"

    for tool_name in ("svxiv", "sxiv"):
        candidate = config_home / tool_name / "exec" / "key-handler"
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def run_key_handler(
    key: str,
    paths: Sequence[Path | str],
    *,
    handler_path: Path | None = None,
    timeout: float = 30.0,
) -> tuple[int, str, str]:
    """Invoke an ``sxiv``-compatible key-handler with newline-delimited paths on stdin.

    Args:
        key: Key token pressed after ``Ctrl+x`` (e.g. ``"e"``, ``"c"``, ``"x"``).
        paths: Selected/current paths fed to the handler's standard input.
        handler_path: Explicit executable path; auto-discovered when omitted.
        timeout: Subprocess timeout in seconds.

    Returns:
        Tuple of ``(returncode, stdout, stderr)``.

    Raises:
        FileNotFoundError: If no executable key-handler is found.
    """
    script = handler_path or find_key_handler()
    if script is None or not script.is_file():
        raise FileNotFoundError(
            "No executable key-handler found at ~/.config/svxiv/exec/key-handler "
            "or ~/.config/sxiv/exec/key-handler"
        )

    stdin_payload = "\n".join(str(p) for p in paths)
    if stdin_payload:
        stdin_payload += "\n"

    proc = subprocess.run(
        [str(script), key],
        input=stdin_payload,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


__all__ = [
    "default_focus_file",
    "find_key_handler",
    "run_key_handler",
    "write_focus_pins",
]
