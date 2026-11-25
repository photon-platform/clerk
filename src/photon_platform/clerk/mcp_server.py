"""Zero-dependency MCP stdio server for ``photon-platform/clerk`` (``clerk mcp`` / ``clerk-mcp``).

Supports both ``Content-Length`` framed and newline-delimited JSON-RPC 2.0 over stdio
on Python 3.13, exposing situational awareness, workspace fleet sweeps, declarative
action discovery/execution, recursive media indexing, todo aggregation, agent symlink
hygiene, and bidirectional Human-AI named focus slots.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import json
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

from . import __version__
from .actions.registry import get_default_registry
from .agents.registry import check_status as agents_check_status
from .agents.registry import sync_links as agents_sync_links
from .census import inspect_node, sweep_workspace
from .config import load_config
from .context import determine_context
from .focus import DEFAULT_SLOT, get_focus, list_focus_slots, set_focus
from .media import MEDIA_KINDS, MEDIA_PRESETS, query_media
from .track.core import _get_summary, get_todos

__all__ = [
    "TOOL_REGISTRY",
    "call_mcp_stdio",
    "handle_rpc_request",
    "main",
    "read_rpc_message",
    "run_stdio_jsonrpc",
    "write_rpc_message",
]

_MODULE_MTIMES: dict[str, float] = {}
_SERVER_START_TIME: float = time.time()

_SERVER_INSTRUCTIONS = (
    "PHOTON Clerk MCP server provides authoritative situational awareness, process routing, "
    "and context-aware action execution across all PHOTON, GEOMETOR, Harmonic Resonance, and "
    "phi-WORKS repositories under ~/PROJECTS. Call clerk_inspect(path) first to discover "
    "archetype, health_flags, governing_skills, companion_mcp_servers, and available_actions "
    "with exact parameter schemas, then execute non-interactive actions via clerk_run_action."
)


def _reload_modified_clerk_modules() -> None:
    """Reload editable ``photon_platform.clerk`` submodules modified on disk since start."""
    prefix = "photon_platform.clerk."
    for mod_name, mod in list(sys.modules.items()):
        if not mod_name.startswith(prefix) or mod_name.endswith(".mcp_server"):
            continue
        mod_file = getattr(mod, "__file__", None)
        if not mod_file or not mod_file.endswith(".py"):
            continue
        try:
            mtime = Path(mod_file).stat().st_mtime
        except OSError:
            continue
        prev = _MODULE_MTIMES.get(mod_name, _SERVER_START_TIME)
        _MODULE_MTIMES[mod_name] = mtime
        if mtime > prev:
            with contextlib.suppress(Exception):
                importlib.reload(mod)


def clerk_inspect(
    path: str = ".",
    include_children: bool = False,
    refresh: bool = False,
) -> dict[str, Any]:
    """Inspect any workspace, org, repo, subtree, file, or OS folder."""
    _reload_modified_clerk_modules()
    return inspect_node(
        path,
        include_children=include_children,
        refresh=refresh,
        include_interactive=False,
    )


def clerk_workspace_sweep(
    org: str | None = None,
    dirty: bool = False,
    non_main: bool = False,
    ahead: bool = False,
    missing_docs: bool = False,
    stale_docs: bool = False,
    has_todos: bool = False,
    needs_attention: bool = False,
    archetype: str | None = None,
    capability: str | None = None,
    query: str | None = None,
    sort_by: str = "health",
    refresh: bool = False,
) -> dict[str, Any]:
    """Sweep repositories across all orgs using the mtime-cached SQLite census."""
    _reload_modified_clerk_modules()
    res = sweep_workspace(
        org=org,
        dirty=dirty,
        non_main=non_main,
        ahead=ahead,
        missing_docs=missing_docs,
        stale_docs=stale_docs,
        has_todos=has_todos,
        needs_attention=needs_attention,
        archetype=archetype,
        capability=capability,
        query=query,
        sort_by=sort_by,
        refresh=refresh,
    )
    return res.to_dict()


def clerk_list_actions(
    path: str = ".",
    include_interactive: bool = False,
) -> dict[str, Any]:
    """List all context-valid actions and JSON parameter schemas at ``path``."""
    _reload_modified_clerk_modules()
    ctx = determine_context(Path(path).expanduser().resolve())
    reg = get_default_registry()
    specs = reg.list_for_context(ctx, include_interactive=include_interactive)
    return {
        "path": str(ctx.path),
        "level": ctx.level,
        "archetype": ctx.archetype,
        "governing_skills": list(ctx.governing_skills),
        "companion_mcp_servers": list(ctx.companion_mcp_servers),
        "count": len(specs),
        "actions": [s.to_dict() for s in specs],
    }


def clerk_run_action(
    path: str,
    action_id: str,
    params: dict[str, Any] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute a registered non-interactive Clerk action at ``path``."""
    _reload_modified_clerk_modules()
    ctx = determine_context(Path(path).expanduser().resolve())
    reg = get_default_registry()
    res = reg.execute(
        ctx,
        action_id,
        params or {},
        dry_run=dry_run,
        allow_interactive=False,
    )
    return res.to_dict()


def clerk_media_query(
    path: str,
    kind: str = "images",
    preset: str = "all",
    pattern: str | None = None,
    recursive: bool = True,
    include_exif: bool = False,
    limit: int = 200,
) -> dict[str, Any]:
    """Query recursive SVGs, rasters, videos, audio, or docs under ``path``."""
    _reload_modified_clerk_modules()
    res = query_media(
        path,
        kind=kind,
        preset=preset,
        pattern=pattern,
        recursive=recursive,
        include_exif=include_exif,
        limit=limit,
    )
    return res.to_dict()


def clerk_track_todos(
    path: str | None = None,
    group: bool = True,
) -> dict[str, Any]:
    """Aggregate ordered todos under workspace, org, or repo ``path``."""
    _reload_modified_clerk_modules()
    base = Path(path).expanduser().resolve() if path else load_config().projects_dir
    todos_map = get_todos(base)
    grouped: dict[str, list[dict[str, Any]]] = {}
    flat: list[dict[str, Any]] = []
    for proj, items in sorted(todos_map.items()):
        proj_items: list[dict[str, Any]] = []
        for item in sorted(items, key=lambda x: x["order"]):
            enriched = dict(item)
            enriched["project"] = proj
            enriched["summary"] = _get_summary(item)
            proj_items.append(enriched)
            flat.append(enriched)
        grouped[proj] = proj_items
    flat.sort(key=lambda x: (x["order"], x["project"], x["filename"]))
    return {
        "root": str(base),
        "total": len(flat),
        "grouped": grouped if group else None,
        "items": flat,
    }


def clerk_agents_status(scope: str = "all") -> dict[str, Any]:
    """Audit canonical skills and agents symlinks across workspaces and global config."""
    _reload_modified_clerk_modules()
    cfg = load_config()
    report = agents_check_status(
        projects_dir=cfg.projects_dir,
        scope=scope,  # type: ignore[arg-type]
    )
    return report.to_dict()


def clerk_agents_sync(
    scope: str = "workspaces",
    dry_run: bool = True,
    prune: bool = False,
) -> dict[str, Any]:
    """Synchronize canonical skills and agents symlinks (defaults to dry_run=True)."""
    _reload_modified_clerk_modules()
    cfg = load_config()
    report = agents_sync_links(
        projects_dir=cfg.projects_dir,
        scope=scope,  # type: ignore[arg-type]
        dry_run=dry_run,
        prune=prune,
    )
    return report.to_dict()


def clerk_focus_get(slot: str = DEFAULT_SLOT, list_all: bool = False) -> dict[str, Any]:
    """Read the Human-AI shared focus state from ``~/.local/state/clerk/focus.json``."""
    _reload_modified_clerk_modules()
    if list_all:
        slots = list_focus_slots()
        return {"slots": {k: v.to_dict() for k, v in slots.items()}, "count": len(slots)}
    entry = get_focus(slot)
    if entry is None:
        return {"slot": slot, "empty": True, "available_slots": sorted(list_focus_slots().keys())}
    return entry.to_dict()


def clerk_focus_set(
    path: str,
    selected_paths: list[str] | None = None,
    note: str | None = None,
    slot: str = DEFAULT_SLOT,
) -> dict[str, Any]:
    """Pin a directory/file and optional selection into a named Human-AI focus slot."""
    _reload_modified_clerk_modules()
    entry = set_focus(
        path,
        selected_paths=selected_paths or (),
        note=note,
        slot=slot,
        source="mcp",
    )
    return entry.to_dict()


TOOL_REGISTRY: dict[str, tuple[Callable[..., dict[str, Any]], dict[str, Any]]] = {
    "clerk_inspect": (
        clerk_inspect,
        {
            "description": (
                "Inspect any workspace, org, repo, subtree, file, or OS directory. Returns "
                "6-level NodeContext, archetype/capabilities, git/docs/codex/studio telemetry, "
                "health_flags, governing_skills, companion_mcp_servers, and available_actions."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Absolute or relative path to inspect.",
                        "default": ".",
                    },
                    "include_children": {
                        "type": "boolean",
                        "description": "Include child repositories or directory listing.",
                        "default": False,
                    },
                    "refresh": {
                        "type": "boolean",
                        "description": "Bypass SQLite census cache and rescan.",
                        "default": False,
                    },
                },
            },
        },
    ),
    "clerk_workspace_sweep": (
        clerk_workspace_sweep,
        {
            "description": (
                "Fast mtime-cached fleet query across all ~127 repositories under ~/PROJECTS "
                "with filters for dirty trees, non-main branches, ahead commits, missing/stale "
                "docs, todos, archetype, capability, and substring search."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "org": {"type": "string", "description": "Optional org filter (e.g. geometor)."},
                    "dirty": {"type": "boolean", "default": False},
                    "non_main": {"type": "boolean", "default": False},
                    "ahead": {"type": "boolean", "default": False},
                    "missing_docs": {"type": "boolean", "default": False},
                    "stale_docs": {"type": "boolean", "default": False},
                    "has_todos": {"type": "boolean", "default": False},
                    "needs_attention": {"type": "boolean", "default": False},
                    "archetype": {"type": "string"},
                    "capability": {"type": "string"},
                    "query": {"type": "string"},
                    "sort_by": {
                        "type": "string",
                        "enum": ["name", "recent", "dirty", "health", "archetype"],
                        "default": "health",
                    },
                    "refresh": {"type": "boolean", "default": False},
                },
            },
        },
    ),
    "clerk_list_actions": (
        clerk_list_actions,
        {
            "description": (
                "List context-valid actions, parameter JSON Schemas, governing skills, "
                "and companion MCP servers for a target path."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "default": "."},
                    "include_interactive": {"type": "boolean", "default": False},
                },
            },
        },
    ),
    "clerk_run_action": (
        clerk_run_action,
        {
            "description": (
                "Execute any registered read/write Clerk action at path (e.g. git.status_diff, "
                "git.large_files, curate.rollup_check, clerk.log, clerk.init, publish.build, "
                "media.svg.render, dev.pytest, dev.ruff)."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Target directory or file path."},
                    "action_id": {"type": "string", "description": "Registered action identifier."},
                    "params": {
                        "type": "object",
                        "description": "Action-specific parameters matching input_schema.",
                    },
                    "dry_run": {"type": "boolean", "default": False},
                },
                "required": ["path", "action_id"],
            },
        },
    ),
    "clerk_media_query": (
        clerk_media_query,
        {
            "description": (
                "Recursively index SVGs, images (with Codex presets: folios, plates, vectors, "
                "social, medallions), videos, audio, or docs under path."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory or file to scan."},
                    "kind": {"type": "string", "enum": list(MEDIA_KINDS), "default": "images"},
                    "preset": {"type": "string", "enum": list(MEDIA_PRESETS), "default": "all"},
                    "pattern": {"type": "string"},
                    "recursive": {"type": "boolean", "default": True},
                    "include_exif": {"type": "boolean", "default": False},
                    "limit": {"type": "integer", "default": 200},
                },
                "required": ["path"],
            },
        },
    ),
    "clerk_track_todos": (
        clerk_track_todos,
        {
            "description": "Aggregate ordered docsrc/todos/ and org todos/ items as structured JSON.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Root path (defaults to ~/PROJECTS)."},
                    "group": {"type": "boolean", "default": True},
                },
            },
        },
    ),
    "clerk_agents_status": (
        clerk_agents_status,
        {
            "description": "Audit canonical skills and agents symlinks across workspaces/global config.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "scope": {
                        "type": "string",
                        "enum": ["all", "workspaces", "global"],
                        "default": "all",
                    }
                },
            },
        },
    ),
    "clerk_agents_sync": (
        clerk_agents_sync,
        {
            "description": "Synchronize canonical skills/agents symlinks (dry_run=True by default).",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "scope": {
                        "type": "string",
                        "enum": ["all", "workspaces", "global"],
                        "default": "workspaces",
                    },
                    "dry_run": {"type": "boolean", "default": True},
                    "prune": {"type": "boolean", "default": False},
                },
            },
        },
    ),
    "clerk_focus_get": (
        clerk_focus_get,
        {
            "description": (
                "Read the current Human-AI shared focus slot (pinned node, marked files from "
                "Clerk UI or svxiv, note, and resolved context) from focus.json."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "slot": {"type": "string", "default": DEFAULT_SLOT},
                    "list_all": {"type": "boolean", "default": False},
                },
            },
        },
    ),
    "clerk_focus_set": (
        clerk_focus_set,
        {
            "description": (
                "Pin a path, optional selected files, and handoff note into a named Human-AI "
                "focus slot so the user can jump directly to it via Clerk UI or `cg`."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory or file path to focus."},
                    "selected_paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional list of highlighted files.",
                    },
                    "note": {"type": "string", "description": "Handoff note for the user."},
                    "slot": {"type": "string", "default": DEFAULT_SLOT},
                },
                "required": ["path"],
            },
        },
    ),
}


def read_rpc_message(stream: BinaryIO) -> tuple[dict[str, Any] | None, str]:
    """Read one JSON-RPC message supporting both Content-Length and line-delimited framing."""
    while True:
        first_line = stream.readline()
        if not first_line:
            return None, "line"
        stripped = first_line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stream.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stream.read(length)
            return json.loads(body.decode("utf-8")), "framed"
        return json.loads(stripped.decode("utf-8")), "line"


def write_rpc_message(stream: BinaryIO, payload: dict[str, Any], mode: str = "line") -> None:
    """Write a JSON-RPC response matching the client's framing mode."""
    raw = json.dumps(payload).encode("utf-8")
    if mode == "framed":
        header = f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
        stream.write(header + raw)
    else:
        stream.write(raw + b"\n")
    stream.flush()


def handle_rpc_request(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 request dictionary and return a response dictionary."""
    msg_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}

    if method.startswith("notifications/") or msg_id is None:
        return None

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "photon-clerk", "version": __version__},
                "instructions": _SERVER_INSTRUCTIONS,
            },
        }

    if method == "tools/list":
        tools_list = [
            {
                "name": name,
                "description": meta["description"],
                "inputSchema": meta["inputSchema"],
            }
            for name, (_, meta) in TOOL_REGISTRY.items()
        ]
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": tools_list}}

    if method == "tools/call":
        tname = params.get("name")
        targs = params.get("arguments") or {}
        if tname not in TOOL_REGISTRY:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Unknown tool: {tname}"},
            }
        fn, _ = TOOL_REGISTRY[tname]
        try:
            with (
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                out = fn(**targs)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def run_stdio_jsonrpc() -> None:
    """Run the MCP JSON-RPC 2.0 server loop over standard input/output."""
    in_stream = sys.stdin.buffer
    out_stream = sys.stdout.buffer
    while True:
        try:
            msg, framing_mode = read_rpc_message(in_stream)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            sys.stderr.write(f"clerk-mcp parse error: {exc}\n")
            continue
        if msg is None:
            break
        resp = handle_rpc_request(msg)
        if resp is not None:
            write_rpc_message(out_stream, resp, mode=framing_mode)


def call_mcp_stdio(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    server_cmd: list[str] | None = None,
    env: dict[str, str] | None = None,
    framing: str = "framed",
) -> dict[str, Any]:
    """Execute a full MCP stdio JSON-RPC handshake + ``tools/call`` round-trip."""
    cmd = server_cmd or [sys.executable, "-m", "photon_platform.clerk.mcp_server"]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    assert proc.stdin is not None and proc.stdout is not None
    try:
        write_rpc_message(
            proc.stdin,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "clerk-mcp-client", "version": __version__},
                },
            },
            mode=framing,
        )
        init_resp, _ = read_rpc_message(proc.stdout)
        if not init_resp or "error" in init_resp:
            raise RuntimeError(f"MCP initialize failed: {init_resp}")

        write_rpc_message(
            proc.stdin,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            mode=framing,
        )
        write_rpc_message(
            proc.stdin,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments},
            },
            mode=framing,
        )
        call_resp, _ = read_rpc_message(proc.stdout)
        if not call_resp or "error" in call_resp:
            raise RuntimeError(f"MCP tools/call failed: {call_resp}")

        result = call_resp["result"]
        text_payload = result["content"][0]["text"]
        parsed = json.loads(text_payload)
        if result.get("isError"):
            raise RuntimeError(parsed.get("error", text_payload))
        return parsed
    finally:
        proc.stdin.close()
        proc.wait(timeout=5)


def main() -> None:
    """Entry point for ``clerk-mcp`` / ``clerk mcp`` stdio server."""
    run_stdio_jsonrpc()


if __name__ == "__main__":
    main()
