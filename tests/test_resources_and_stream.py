"""Tests for Phase 5: resources/ archival explorer, streaming action console, and sticky audio bar."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from photon_platform.clerk.config import ClerkConfig
from photon_platform.clerk.inspect_tree import inspect_resources_tree
from photon_platform.clerk.server.app import create_app


def _make_codex_workspace(tmp_path: Path) -> tuple[ClerkConfig, Path]:
    ws = tmp_path / "PROJECTS"
    repo = ws / "geometor" / "byrne-demo"
    (repo / ".git").mkdir(parents=True)

    # resources/ with edition + 2 folios + folio_map.json + loose asset
    ed = repo / "resources" / "ed1847"
    f1 = ed / "0001"
    f2 = ed / "0002"
    f1.mkdir(parents=True)
    f2.mkdir(parents=True)
    (ed / "folio_map.json").write_text('{"0001": "title"}', encoding="utf-8")
    (f1 / "0001.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (f2 / "0002.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (repo / "resources" / "archive_notes.txt").write_text("Archival provenance.\n", encoding="utf-8")

    # Mirror in docsrc/ for folio 0001 (RST + SVG), while 0002 has only scan
    doc_f1 = repo / "docsrc" / "ed1847" / "0001"
    doc_f1.mkdir(parents=True)
    (doc_f1 / "index.rst").write_text("Folio 0001\n==========\n", encoding="utf-8")
    (doc_f1 / "plate1.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle r="4"/></svg>',
        encoding="utf-8",
    )

    cfg = ClerkConfig(
        projects_dir=ws,
        config_dir=tmp_path / "config",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    return cfg, repo


def test_inspect_resources_tree_and_api(tmp_path: Path) -> None:
    cfg, repo = _make_codex_workspace(tmp_path)
    tree = inspect_resources_tree(repo / "resources", repo_root=repo)

    assert tree["kind"] == "resources_tree"
    assert tree["has_folio_map"] is True
    assert tree["totals"]["editions"] == 1
    assert tree["totals"]["folios"] == 2
    assert tree["totals"]["with_scan"] == 2
    assert tree["totals"]["with_rst"] == 1
    assert tree["totals"]["with_svg"] == 1

    by_id = {f["id"]: f for f in tree["folios"]}
    assert by_id["0001"]["status"] == "complete"
    assert by_id["0001"]["has_rst"] is True
    assert by_id["0001"]["svg_count"] == 1
    assert by_id["0002"]["status"] == "scanned"
    assert by_id["0002"]["has_rst"] is False

    app = create_app(cfg)
    with TestClient(app) as client:
        r = client.get("/api/tree/resources", params={"path": str(repo / "resources")})
        assert r.status_code == 200
        body = r.json()
        assert body["totals"]["folios"] == 2

        html = client.get("/").text
        assert 'id="audio-bar"' in html
        assert 'id="btn-audio-stop"' in html
        assert 'id="btn-console-stop"' in html


def test_streaming_action_endpoint_and_cancel_unknown(tmp_path: Path) -> None:
    cfg, repo = _make_codex_workspace(tmp_path)
    app = create_app(cfg)

    with TestClient(app) as client:
        # Fast non-subprocess action executes directly via /api/actions/run_stream
        r_fast = client.post(
            "/api/actions/run_stream",
            json={"path": str(repo), "action_id": "git.large_files", "params": {}, "dry_run": False},
        )
        assert r_fast.status_code == 200
        body = r_fast.json()
        assert body["ok"] is True
        assert body["streaming"] is False
        assert body["run_id"]

        # Cancel unknown run_id returns clean non-error JSON
        r_cancel = client.post("/api/actions/cancel/nonexistent123")
        assert r_cancel.status_code == 200
        assert r_cancel.json()["cancelled"] is False
