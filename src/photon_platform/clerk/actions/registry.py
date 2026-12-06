"""Core ActionSpec, ActionResult, JSON Schema validation, and ActionRegistry."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from ..context import Context

__all__ = [
    "ACTION_GROUPS",
    "ActionProminence",
    "ActionRegistry",
    "ActionResult",
    "ActionSafety",
    "ActionScope",
    "ActionSpec",
    "get_default_registry",
    "recommend_action_ids",
    "summarize_action_groups",
    "validate_against_schema",
]

ActionSafety = Literal["read", "write", "interactive"]
ActionScope = Literal["repo", "file", "workspace"]
ActionProminence = Literal["primary", "secondary", "palette_only"]

ACTION_GROUPS: tuple[dict[str, str], ...] = (
    {"id": "docs", "label": "Docs & Publish", "short": "Docs", "key": "d"},
    {"id": "git", "label": "Git & Release", "short": "Git", "key": "g"},
    {"id": "code", "label": "Code & Quality", "short": "Code", "key": "c"},
    {"id": "media", "label": "Media & Studio", "short": "Media", "key": "m"},
    {"id": "system", "label": "System & Files", "short": "System", "key": "s"},
)

_CATEGORY_TO_GROUP: dict[str, str] = {
    "docs": "docs",
    "git": "git",
    "code": "code",
    "media": "media",
    "studio": "media",
    "agent": "system",
    "clerk": "system",
    "fs": "system",
    "inspect": "system",
    "open": "system",
}

_TYPE_CHECKERS: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "array": (list, tuple),
    "object": (dict,),
}


@dataclass(frozen=True)
class ActionResult:
    """Structured JSON-serializable output returned by every Clerk action."""

    ok: bool
    action_id: str
    path: str
    dry_run: bool = False
    summary: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize result to a JSON-compatible dictionary."""
        return {
            "ok": self.ok,
            "action_id": self.action_id,
            "path": self.path,
            "dry_run": self.dry_run,
            "summary": self.summary,
            "data": self.data,
            "error": self.error,
            "elapsed_ms": round(self.elapsed_ms, 2),
        }


ActionHandler = Callable[[Context, dict[str, Any], bool], ActionResult]


@dataclass(frozen=True)
class ActionSpec:
    """Declarative specification for one context-aware Clerk action."""

    id: str
    title: str
    description: str
    category: str
    levels: frozenset[str]
    handler: ActionHandler
    key: str | None = None
    requires: frozenset[str] = frozenset()
    archetypes: frozenset[str] | None = None
    safety: ActionSafety = "read"
    group: str = ""
    scope: ActionScope = "repo"
    danger: bool = False
    prominence: ActionProminence = "secondary"
    mnemonic: str | None = None
    input_schema: dict[str, Any] = field(
        default_factory=lambda: {"type": "object", "properties": {}}
    )

    @property
    def resolved_group(self) -> str:
        """Return normalized UI domain group (``docs|git|code|media|system``)."""
        if self.group:
            return self.group
        return _CATEGORY_TO_GROUP.get(self.category, "system")

    def applies_to(self, ctx: Context) -> bool:
        """Return whether this action is valid for the given :class:`Context`."""
        if ctx.level not in self.levels:
            return False
        if self.requires and not self.requires.issubset(ctx.capabilities):
            return False
        return not (self.archetypes is not None and ctx.archetype not in self.archetypes)

    def to_dict(self) -> dict[str, Any]:
        """Serialize metadata and JSON Schema (excluding the Python callable)."""
        required_fields = self.input_schema.get("required") or []
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "group": self.resolved_group,
            "scope": self.scope,
            "danger": self.danger,
            "prominence": self.prominence,
            "mnemonic": self.mnemonic,
            "has_required_params": bool(required_fields),
            "key": self.key,
            "levels": sorted(self.levels),
            "requires": sorted(self.requires),
            "archetypes": sorted(self.archetypes) if self.archetypes is not None else None,
            "safety": self.safety,
            "input_schema": self.input_schema,
        }


def summarize_action_groups(specs: list[ActionSpec]) -> list[dict[str, Any]]:
    """Return ordered domain group metadata with counts for ``specs``."""
    counts: dict[str, int] = {}
    for spec in specs:
        g = spec.resolved_group
        counts[g] = counts.get(g, 0) + 1
    out: list[dict[str, Any]] = []
    for meta in ACTION_GROUPS:
        gid = meta["id"]
        cnt = counts.get(gid, 0)
        if cnt > 0:
            out.append({**meta, "count": cnt})
    return out


def recommend_action_ids(
    ctx: Context,
    specs: list[ActionSpec],
    *,
    repo_info: dict[str, Any] | None = None,
) -> list[str]:
    """Rank high-value contextual action IDs for the current node & live repo health."""
    available = {s.id for s in specs}
    picks: list[str] = []

    def _add(aid: str) -> None:
        if aid in available and aid not in picks:
            picks.append(aid)

    if ctx.level in {"workspace", "org"}:
        _add("clerk.init")
        _add("clerk.doctor")
        _add("clerk.agents_status")
        _add("clerk.track")
    elif ctx.level == "file":
        if ctx.path.suffix.lower() in {".svg", ".svgz"}:
            _add("media.svg.render")
        _add("open.editor")
        _add("open.default")
        _add("fs.trash")
    else:
        # Repo / subtree health-aware ranking
        docs_status = str((repo_info or {}).get("docs_status") or "")
        is_dirty = bool((repo_info or {}).get("is_dirty"))
        if docs_status in {"stale", "missing"}:
            _add("publish.build")
        if is_dirty:
            _add("curate.rollup_check")
            _add("git.large_files")
        if "folio_scans" in ctx.capabilities:
            _add("publish.folio_links")
        if "has_tests" in ctx.capabilities:
            _add("dev.pytest")
        if "python_pkg" in ctx.capabilities:
            _add("dev.ruff")
        if "sphinx_docs" in ctx.capabilities:
            _add("publish.build")
            _add("clerk.log")
        if "book_codex" in ctx.capabilities:
            _add("publish.epub")
        if "studio_video" in ctx.capabilities:
            _add("studio.archive_scan")
        _add("curate.rollup_check")
        _add("git.status_diff")

    # Fill up to 6 with remaining non-danger primary actions
    for spec in specs:
        if len(picks) >= 6:
            break
        if spec.prominence == "primary" and not spec.danger and spec.scope == "repo":
            _add(spec.id)

    return picks[:6]


def validate_against_schema(schema: dict[str, Any], params: dict[str, Any]) -> list[str]:
    """Validate ``params`` against a subset of JSON Schema (required, types, enums).

    Args:
        schema: JSON Schema object definition (``properties``, ``required``).
        params: Caller-supplied parameter dictionary.

    Returns:
        List of human-readable validation error strings (empty when valid).
    """
    errors: list[str] = []
    required = schema.get("required") or []
    properties = schema.get("properties") or {}

    for req_key in required:
        if req_key not in params or params[req_key] is None:
            errors.append(f"Missing required parameter: '{req_key}'")

    for key, val in params.items():
        if key not in properties or val is None:
            continue
        prop = properties[key]
        expected_type = prop.get("type")
        if expected_type in _TYPE_CHECKERS:
            # Guard against bool being a subclass of int in Python
            if expected_type in {"integer", "number"} and isinstance(val, bool):
                errors.append(f"Parameter '{key}' must be {expected_type}, got boolean")
                continue
            if not isinstance(val, _TYPE_CHECKERS[expected_type]):
                errors.append(
                    f"Parameter '{key}' must be {expected_type}, got {type(val).__name__}"
                )
                continue
        enum_vals = prop.get("enum")
        if enum_vals is not None and val not in enum_vals:
            errors.append(f"Parameter '{key}' must be one of {enum_vals}, got {val!r}")

    return errors


class ActionRegistry:
    """Central registry of context-aware actions shared by CLI, Web UI, and MCP."""

    def __init__(self) -> None:
        self._actions: dict[str, ActionSpec] = {}

    def register(self, spec: ActionSpec) -> None:
        """Register or replace an :class:`ActionSpec` by its unique ``id``."""
        self._actions[spec.id] = spec

    def get(self, action_id: str) -> ActionSpec | None:
        """Look up an action by ``action_id``."""
        return self._actions.get(action_id)

    def list_all(self) -> list[ActionSpec]:
        """Return all registered actions sorted by category and id."""
        return sorted(self._actions.values(), key=lambda s: (s.category, s.id))

    def list_for_context(
        self,
        ctx: Context,
        *,
        include_interactive: bool = True,
    ) -> list[ActionSpec]:
        """Return all actions valid at ``ctx`` sorted by category and id."""
        matched = [
            spec
            for spec in self._actions.values()
            if spec.applies_to(ctx) and (include_interactive or spec.safety != "interactive")
        ]
        return sorted(matched, key=lambda s: (s.category, s.id))

    def execute(
        self,
        ctx: Context,
        action_id: str,
        params: dict[str, Any] | None = None,
        *,
        dry_run: bool = False,
        allow_interactive: bool = True,
    ) -> ActionResult:
        """Validate and execute a registered action against ``ctx``.

        Args:
            ctx: Resolved :class:`Context` for the target path.
            action_id: Registered action identifier (e.g. ``"publish.build"``).
            params: Optional parameter dictionary matching ``spec.input_schema``.
            dry_run: Request dry-run execution when supported by the action.
            allow_interactive: Reject ``interactive`` GUI actions when ``False`` (e.g. MCP).

        Returns:
            Structured :class:`ActionResult`.
        """
        t0 = time.perf_counter()
        spec = self.get(action_id)
        if spec is None:
            return ActionResult(
                ok=False,
                action_id=action_id,
                path=str(ctx.path),
                dry_run=dry_run,
                error=f"Unknown action: '{action_id}'",
            )

        if not spec.applies_to(ctx):
            return ActionResult(
                ok=False,
                action_id=action_id,
                path=str(ctx.path),
                dry_run=dry_run,
                error=(
                    f"Action '{action_id}' is not applicable at {ctx.path} "
                    f"(level={ctx.level}, archetype={ctx.archetype})"
                ),
            )

        if spec.safety == "interactive" and not allow_interactive:
            return ActionResult(
                ok=False,
                action_id=action_id,
                path=str(ctx.path),
                dry_run=dry_run,
                error=(
                    f"Action '{action_id}' is an interactive GUI action and cannot run "
                    "non-interactively."
                ),
            )

        call_params = dict(params or {})
        val_errors = validate_against_schema(spec.input_schema, call_params)
        if val_errors:
            return ActionResult(
                ok=False,
                action_id=action_id,
                path=str(ctx.path),
                dry_run=dry_run,
                error="; ".join(val_errors),
            )

        try:
            res = spec.handler(ctx, call_params, dry_run)
            elapsed = (time.perf_counter() - t0) * 1000.0
            return ActionResult(
                ok=res.ok,
                action_id=res.action_id,
                path=res.path,
                dry_run=res.dry_run,
                summary=res.summary,
                data=res.data,
                error=res.error,
                elapsed_ms=elapsed,
            )
        except Exception as exc:  # noqa: BLE001
            elapsed = (time.perf_counter() - t0) * 1000.0
            return ActionResult(
                ok=False,
                action_id=action_id,
                path=str(ctx.path),
                dry_run=dry_run,
                error=str(exc),
                elapsed_ms=elapsed,
            )


_DEFAULT_REGISTRY: ActionRegistry | None = None


def get_default_registry() -> ActionRegistry:
    """Return the process-wide default :class:`ActionRegistry` populated with built-ins and adapters."""
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        from .adapters import register_adapter_actions
        from .builtins import register_builtin_actions

        reg = ActionRegistry()
        register_builtin_actions(reg)
        register_adapter_actions(reg)
        _DEFAULT_REGISTRY = reg
    return _DEFAULT_REGISTRY
