"""Unit and subprocess stdio round-trip tests for ``photon_platform.clerk.mcp_server``."""

from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

from photon_platform.clerk.mcp_server import (
    TOOL_REGISTRY,
    call_mcp_stdio,
    handle_rpc_request,
    read_rpc_message,
    write_rpc_message,
)


def _setup_workspace(tmp_path: Path) -> tuple[Path, Path]:
    ws = tmp_path / "PROJECTS"
    repo = ws / "geometor" / "demo-book"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "t@example.com"], cwd=repo, check=True, capture_output=True
    )
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "geometor-demo-book"\nversion = "0.2.0"\n',
        encoding="utf-8",
    )
    (repo / "docsrc" / "todos").mkdir(parents=True)
    (repo / "docsrc" / "conf.py").write_text("project = 'demo'\n", encoding="utf-8")
    (repo / "docsrc" / "index.rst").write_text(
        ":layout: book\n:book_title: Demo Book\n\nDemo Book\n=========\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "todos" / "t1.rst").write_text(
        ":order: 1\n\nVerify Diagrams\n===============\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "_static").mkdir(parents=True)
    (repo / "docsrc" / "_static" / "medallion.svg").write_text("<svg/>", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    return ws, repo


def test_rpc_framing_and_protocol_handlers() -> None:
    """Verify both Content-Length and NDJSON framing plus initialize/ping/tools/list."""
    for mode in ("framed", "line"):
        buf = io.BytesIO()
        payload = {"jsonrpc": "2.0", "id": 7, "method": "ping"}
        write_rpc_message(buf, payload, mode=mode)
        buf.seek(0)
        decoded, detected = read_rpc_message(buf)
        assert decoded == payload
        assert detected == mode

    init = handle_rpc_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init is not None
    assert init["result"]["serverInfo"]["name"] == "photon-clerk"
    assert "clerk_inspect" in init["result"]["instructions"]

    assert handle_rpc_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert handle_rpc_request({"jsonrpc": "2.0", "id": 2, "method": "ping"}) == {
        "jsonrpc": "2.0",
        "id": 2,
        "result": {},
    }

    listed = handle_rpc_request({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    assert listed is not None
    names = {t["name"] for t in listed["result"]["tools"]}
    assert names == set(TOOL_REGISTRY.keys())
    assert {
        "clerk_inspect",
        "clerk_workspace_sweep",
        "clerk_list_actions",
        "clerk_run_action",
        "clerk_media_query",
        "clerk_track_todos",
        "clerk_agents_status",
        "clerk_agents_sync",
        "clerk_focus_get",
        "clerk_focus_set",
    }.issubset(names)

    unknown = handle_rpc_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "clerk_nonexistent", "arguments": {}},
        }
    )
    assert unknown is not None and unknown["error"]["code"] == -32601


def test_mcp_stdio_roundtrip_all_core_tools(tmp_path: Path) -> None:
    """Run full subprocess JSON-RPC 2.0 round-trips against `python -m photon_platform.clerk.mcp_server`."""
    ws, repo = _setup_workspace(tmp_path)
    env = dict(os.environ)
    env["CLERK_PROJECTS_DIR"] = str(ws)
    env["CLERK_CACHE_DIR"] = str(tmp_path / "cache")
    env["CLERK_STATE_DIR"] = str(tmp_path / "state")
    env["CLERK_CONFIG_DIR"] = str(tmp_path / "cfg")
    cmd = [sys.executable, "-m", "photon_platform.clerk.mcp_server"]

    # 1. clerk_inspect (framed)
    insp = call_mcp_stdio("clerk_inspect", {"path": str(repo)}, server_cmd=cmd, env=env, framing="framed")
    assert insp["context"]["archetype"] == "codex"
    assert insp["repo"]["version"] == "0.2.0"
    assert any(a["id"] == "publish.build" for a in insp["available_actions"])
    assert all(a["safety"] != "interactive" for a in insp["available_actions"])

    # 2. clerk_workspace_sweep (line-delimited NDJSON)
    swp = call_mcp_stdio("clerk_workspace_sweep", {"missing_docs": True}, server_cmd=cmd, env=env, framing="line")
    assert swp["matched_repos"] == 1
    assert swp["repos"][0]["name"] == "demo-book"

    # 3. clerk_list_actions & clerk_run_action
    acts = call_mcp_stdio("clerk_list_actions", {"path": str(repo)}, server_cmd=cmd, env=env)
    assert "scriptorium-codex" in acts["governing_skills"]
    assert "publish" in acts["companion_mcp_servers"]

    run_res = call_mcp_stdio(
        "clerk_run_action",
        {"path": str(repo), "action_id": "git.status_diff"},
        server_cmd=cmd,
        env=env,
    )
    assert run_res["ok"] is True

    # 4. clerk_media_query & clerk_track_todos
    med = call_mcp_stdio(
        "clerk_media_query",
        {"path": str(repo), "kind": "images", "preset": "medallions"},
        server_cmd=cmd,
        env=env,
    )
    assert med["total_matched"] == 1

    todos = call_mcp_stdio("clerk_track_todos", {"path": str(ws)}, server_cmd=cmd, env=env)
    assert todos["total"] == 1
    assert todos["items"][0]["summary"] == "Verify Diagrams"

    # 5. clerk_focus_set & clerk_focus_get with named slot
    pinned = call_mcp_stdio(
        "clerk_focus_set",
        {
            "path": str(repo),
            "selected_paths": [str(repo / "docsrc" / "_static" / "medallion.svg")],
            "note": "Inspect medallion",
            "slot": "agent-1",
        },
        server_cmd=cmd,
        env=env,
    )
    assert pinned["slot"] == "agent-1"

    fetched = call_mcp_stdio("clerk_focus_get", {"slot": "agent-1"}, server_cmd=cmd, env=env)
    assert fetched["path"] == str(repo.resolve())
    assert fetched["note"] == "Inspect medallion"
