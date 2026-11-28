"""FastAPI TestClient & EventBus tests for ``clerkd`` ASGI server."""

from __future__ import annotations

import asyncio
import base64
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from photon_platform.clerk.config import ClerkConfig
from photon_platform.clerk.server.app import create_app
from photon_platform.clerk.server.events import EventBus

# Minimal valid 1x1 PNG bytes
_TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _make_synthetic_workspace(tmp_path: Path) -> tuple[ClerkConfig, Path]:
    ws = tmp_path / "PROJECTS"
    repo = ws / "geometor" / "sample_codex"
    (repo / "src" / "sample_codex").mkdir(parents=True)
    (repo / "docsrc" / "todos").mkdir(parents=True)
    (repo / "resources").mkdir(parents=True)

    (repo / "pyproject.toml").write_text(
        '[project]\nname = "sample-codex"\nversion = "0.1.0"\ndescription = "Sample codex"\n',
        encoding="utf-8",
    )
    (repo / "src" / "sample_codex" / "mod.py").write_text(
        "class Point:\n    def norm(self):\n        return 1\n\ndef helper():\n    return 2\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "index.rst").write_text(
        ":layout: book\n:book_title: Sample Codex\n\nSample Codex\n============\n\nOverview\n--------\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "todos" / "01_verify.rst").write_text(
        "Verify Plates\n=============\n\nCheck folio SVG alignment.\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "0001.g1.png").write_bytes(_TINY_PNG)
    (repo / "docsrc" / "0001.g1.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" class="euclid-graphic">'
        '<image href="0001.g1.png" width="100" height="100"/>'
        '<circle cx="50" cy="50" r="30" class="circle"/>'
        "</svg>",
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=repo, check=True)

    cfg = ClerkConfig(
        projects_dir=ws,
        config_dir=tmp_path / "config",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    return cfg, repo


def test_server_core_routes_and_openapi(tmp_path: Path) -> None:
    cfg, repo = _make_synthetic_workspace(tmp_path)
    app = create_app(cfg)

    with TestClient(app) as client:
        # Static UI & OpenAPI
        assert client.get("/").status_code == 200
        assert "PHOTON Clerk" in client.get("/").text
        assert client.get("/static/clerk.css").status_code == 200
        assert client.get("/static/clerk.js").status_code == 200

        openapi = client.get("/openapi.json")
        assert openapi.status_code == 200
        paths = openapi.json()["paths"]
        assert "/api/inspect" in paths
        assert "/api/actions/run" in paths
        assert "/api/events" in paths

        # Health & config
        health = client.get("/api/health").json()
        assert health["ok"] is True
        assert health["service"] == "clerkd"

        config_data = client.get("/api/config").json()
        assert config_data["config"]["projects_dir"] == str(cfg.projects_dir)

        # Inspect at workspace, org, repo
        ws_ins = client.get("/api/inspect", params={"include_children": "true"}).json()
        assert ws_ins["context"]["level"] == "workspace"
        assert ws_ins["workspace"]["total_repos"] == 1
        assert len(ws_ins["available_actions"]) > 0

        repo_ins = client.get("/api/inspect", params={"path": str(repo)}).json()
        assert repo_ins["context"]["level"] == "repo"
        assert repo_ins["repo"]["name"] == "sample_codex"
        assert repo_ins["repo"]["archetype"] == "codex"

        # Sweep
        sweep = client.get("/api/sweep", params={"org": "geometor"}).json()
        assert sweep["total_repos"] == 1
        assert sweep["repos"][0]["name"] == "sample_codex"

        # Listing normal + flattened
        listing = client.get("/api/list", params={"path": str(repo)}).json()
        names = {e["name"] for e in listing["items"]}
        assert "docsrc" in names
        assert "pyproject.toml" in names

        flat = client.get("/api/list", params={"path": str(repo), "flatten": "true"}).json()
        assert flat["flattened"] is True
        assert any("0001.g1.svg" in e["name"] for e in flat["items"])


def test_server_previews_css_media_and_todos(tmp_path: Path) -> None:
    cfg, repo = _make_synthetic_workspace(tmp_path)
    app = create_app(cfg)

    with TestClient(app) as client:
        # SVG preview rewrites relative href -> /api/raw & resolves paired raster
        svg_path = repo / "docsrc" / "0001.g1.svg"
        svg_prev = client.get("/api/preview", params={"path": str(svg_path)}).json()
        assert svg_prev["kind"] == "svg"
        assert svg_prev["profile"] == "publish"
        assert "/api/raw?path=" in svg_prev["markup"]
        assert svg_prev["paired_url"] is not None

        # Raw PNG
        png_path = repo / "docsrc" / "0001.g1.png"
        png_prev = client.get("/api/preview", params={"path": str(png_path)}).json()
        assert png_prev["kind"] == "image"
        raw_res = client.get(png_prev["raw_url"])
        assert raw_res.status_code == 200
        assert raw_res.headers["content-type"].startswith("image/png")

        # Python AST symbols, Pygments syntax highlighting & RST headings
        py_prev = client.get(
            "/api/preview", params={"path": str(repo / "src" / "sample_codex" / "mod.py")}
        ).json()
        assert py_prev["kind"] == "text"
        assert py_prev["lexer"] == "Python"
        assert py_prev["line_count"] == 6
        assert '<span class="hl-k">def</span>' in py_prev["highlighted_html"]
        assert 'data-line="1"' in py_prev["highlighted_html"]
        sym_names = [s["name"] for s in py_prev["symbols"]]
        assert "Point" in sym_names
        assert "helper" in sym_names

        rst_prev = client.get("/api/preview", params={"path": str(repo / "docsrc" / "index.rst")}).json()
        assert "Sample Codex" in rst_prev["headings"]
        assert rst_prev["heading_items"][0]["text"] == "Sample Codex"
        assert rst_prev["heading_items"][0]["line"] == 4
        assert "hl-gh" in rst_prev["highlighted_html"]

        # Highlighter escapes HTML safely and handles multi-line strings + shebangs
        from photon_platform.clerk.server.highlight import highlight_source

        html_out, lex_name, nlines = highlight_source(
            '"""line1\n<script>alert(1)</script>"""\ndef go():\n    return 1\n',
            "demo.py",
        )
        assert lex_name == "Python"
        assert nlines == 4
        assert "<script>" not in html_out
        assert "&lt;script&gt;" in html_out
        assert html_out.count('class="code-line"') == 4

        sh_html, sh_lex, _ = highlight_source("#!/usr/bin/env bash\necho hi\n", "runner")
        assert "Bash" in sh_lex
        assert "hl-" in sh_html

        # Shared svxiv CSS channels
        assert client.get("/api/css/base").status_code == 200
        assert client.get("/api/css/theme/parchment").status_code == 200
        assert client.get("/api/css/profile/geometor").status_code == 200
        assert client.get("/api/css/unknown/x").status_code == 404

        # Media & Todos
        media = client.get("/api/media", params={"path": str(repo), "kind": "images"}).json()
        assert media["total_matched"] == 2
        todos = client.get("/api/todos", params={"path": str(repo)}).json()
        assert todos["total"] >= 1


def test_server_actions_fs_clipboard_and_focus(tmp_path: Path) -> None:
    cfg, repo = _make_synthetic_workspace(tmp_path)
    app = create_app(cfg)

    with TestClient(app) as client:
        # Actions list & run
        acts = client.get("/api/actions", params={"path": str(repo)}).json()
        ids = {a["id"] for a in acts["actions"]}
        assert "git.status_diff" in ids

        run_res = client.post(
            "/api/actions/run",
            json={"path": str(repo), "action_id": "git.status_diff", "params": {}, "dry_run": False},
        ).json()
        assert run_res["ok"] is True

        # Safe filesystem ops + clipboard
        sandbox = tmp_path / "fs_ops"
        sandbox.mkdir()
        assert client.post("/api/fs/mkdir", json={"parent": str(sandbox), "name": "sub"}).json()["ok"]
        assert client.post(
            "/api/fs/touch",
            json={"parent": str(sandbox), "name": "a.txt", "content": "hello"},
        ).json()["ok"]
        assert client.post(
            "/api/fs/rename", json={"src": str(sandbox / "a.txt"), "new_name": "b.txt"}
        ).json()["ok"]
        assert (sandbox / "b.txt").is_file()

        clip = client.post(
            "/api/clipboard", json={"mode": "copy", "paths": [str(sandbox / "b.txt")]}
        ).json()
        assert clip["mode"] == "copy"
        assert len(clip["paths"]) == 1

        copied = client.post(
            "/api/fs/copy",
            json={"sources": [str(sandbox / "b.txt")], "dest_dir": str(sandbox / "sub")},
        ).json()
        assert copied["ok"] is True
        assert (sandbox / "sub" / "b.txt").is_file()

        trash_dry = client.post(
            "/api/fs/trash",
            json={"paths": [str(sandbox / "sub" / "b.txt")], "dry_run": True},
        ).json()
        assert trash_dry["ok"] is True
        assert (sandbox / "sub" / "b.txt").is_file()

        # Focus CRUD
        created = client.post(
            "/api/focus",
            json={
                "path": str(repo),
                "selected_paths": [str(repo / "docsrc" / "0001.g1.svg")],
                "note": "review plate 1",
                "slot": "ai",
                "source": "ui",
            },
        ).json()
        assert created["slot"] == "ai"
        got = client.get("/api/focus", params={"slot": "ai"}).json()
        assert got["note"] == "review plate 1"
        deleted = client.delete("/api/focus/ai").json()
        assert deleted["cleared"] is True


def test_event_bus_multitab_fanout() -> None:
    async def _run() -> None:
        bus = EventBus()
        bus.bind_loop(asyncio.get_running_loop())
        gen1 = bus.subscribe()
        gen2 = bus.subscribe()

        f1 = await anext(gen1)
        f2 = await anext(gen2)
        assert "event: connected" in f1
        assert "event: connected" in f2
        assert bus.subscriber_count == 2

        bus.publish("focus_updated", {"slot": "default", "path": "/tmp/x"})
        ev1 = await anext(gen1)
        ev2 = await anext(gen2)
        assert "event: focus_updated" in ev1
        assert '"slot":"default"' in ev2

        await gen1.aclose()
        await gen2.aclose()
        assert bus.subscriber_count == 0

    asyncio.run(_run())
