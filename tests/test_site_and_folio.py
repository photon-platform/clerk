"""Tests for built-in /site/ static serving, site launchers, and managed Folio Review sessions."""

from __future__ import annotations

import gzip
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from photon_platform.clerk.actions.registry import get_default_registry
from photon_platform.clerk.config import ClerkConfig
from photon_platform.clerk.context import determine_context
from photon_platform.clerk.launchers import (
    build_site_url,
    launch_folio_viewer,
    launch_site_viewer,
    list_folio_sessions,
    make_gtk_app_id,
    resolve_site_root,
    stop_folio_session,
)
from photon_platform.clerk.server.app import create_app


def _make_workspace_with_site(tmp_path: Path) -> tuple[ClerkConfig, Path, Path]:
    ws = tmp_path / "PROJECTS"

    # 1. Sphinx codex repo with built docs/ AND folio scans
    codex = ws / "geometor" / "euclid-demo"
    (codex / "docsrc" / "book1").mkdir(parents=True)
    (codex / "docsrc" / "conf.py").write_text("project = 'Euclid Demo'\n", encoding="utf-8")
    (codex / "docsrc" / "index.rst").write_text(
        ":layout: book\n:book_title: Euclid Demo\n\nEuclid Demo\n===========\n",
        encoding="utf-8",
    )
    (codex / "docsrc" / "book1" / "index.rst").write_text(
        "Book I\n======\n\nPropositions.\n",
        encoding="utf-8",
    )
    (codex / "docs" / "book1").mkdir(parents=True)
    (codex / "docs" / "_static").mkdir(parents=True)
    (codex / "docs" / "index.html").write_text(
        "<!doctype html><html><head><link rel='stylesheet' href='_static/app.css'></head>"
        "<body><h1>Euclid Built Site</h1></body></html>",
        encoding="utf-8",
    )
    (codex / "docs" / "book1" / "index.html").write_text(
        "<html><body><h2>Book I HTML</h2></body></html>",
        encoding="utf-8",
    )
    (codex / "docs" / "_static" / "app.css").write_text("body { color: #e8b85a; }\n", encoding="utf-8")
    (codex / "docs" / "_static" / "plate.svgz").write_bytes(
        gzip.compress(b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="10"/></svg>')
    )
    (codex / "resources" / "ed1").mkdir(parents=True)
    (codex / "resources" / "ed1" / "folio_map.json").write_text("{}", encoding="utf-8")

    # 2. Pure static HTML repo (index.html directly at root, no docs/)
    static_repo = ws / "phiarchitect" / "landing.com"
    static_repo.mkdir(parents=True)
    (static_repo / "index.html").write_text("<html><body>Landing Root</body></html>", encoding="utf-8")

    # 3. Unbuilt Sphinx repo (no docs/index.html yet)
    unbuilt = ws / "photon-platform" / "unbuilt"
    (unbuilt / "docsrc").mkdir(parents=True)
    (unbuilt / "docsrc" / "conf.py").write_text("project = 'Unbuilt'\n", encoding="utf-8")

    cfg = ClerkConfig(
        projects_dir=ws,
        config_dir=tmp_path / "config",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    return cfg, codex, static_repo


def test_gtk_app_id_sanitization() -> None:
    assert make_gtk_app_id("org.photon.Site", "geometor", "euclid-demo") == "org.photon.Site.geometor.euclid_demo"
    assert make_gtk_app_id("org.photon.Folio", "phiarchitect", "GOR-9") == "org.photon.Folio.phiarchitect.GOR_9"
    assert make_gtk_app_id("org.photon.Site", "phiarchitect", "phiarchitect.com") == "org.photon.Site.phiarchitect.phiarchitect_com"
    assert make_gtk_app_id("org.photon.Site", "org", "9lives") == "org.photon.Site.org._9lives"


def test_site_serving_routes_and_metadata(tmp_path: Path) -> None:
    cfg, codex, static_repo = _make_workspace_with_site(tmp_path)
    app = create_app(cfg)

    assert resolve_site_root(codex) == (codex / "docs").resolve()
    assert resolve_site_root(static_repo) == static_repo.resolve()
    assert build_site_url(codex, projects_dir=cfg.projects_dir) == "/site/geometor/euclid-demo/"
    assert (
        build_site_url(codex, projects_dir=cfg.projects_dir, subpath="book1/index.html")
        == "/site/geometor/euclid-demo/book1/index.html"
    )

    with TestClient(app) as client:
        # Missing trailing slash redirects cleanly so relative assets work
        r_redir = client.get("/site/geometor/euclid-demo", follow_redirects=False)
        assert r_redir.status_code == 307
        assert r_redir.headers["location"] == "/site/geometor/euclid-demo/"

        # Root index.html
        r_idx = client.get("/site/geometor/euclid-demo/")
        assert r_idx.status_code == 200
        assert "Euclid Built Site" in r_idx.text
        assert r_idx.headers["cache-control"] == "no-cache"

        # Nested directory redirect & page
        r_dir = client.get("/site/geometor/euclid-demo/book1", follow_redirects=False)
        assert r_dir.status_code == 307
        assert r_dir.headers["location"] == "/site/geometor/euclid-demo/book1/"
        r_b1 = client.get("/site/geometor/euclid-demo/book1/")
        assert r_b1.status_code == 200
        assert "Book I HTML" in r_b1.text

        # Static CSS & SVGZ
        r_css = client.get("/site/geometor/euclid-demo/_static/app.css")
        assert r_css.status_code == 200
        assert "text/css" in r_css.headers["content-type"]

        r_svgz = client.get("/site/geometor/euclid-demo/_static/plate.svgz")
        assert r_svgz.status_code == 200
        assert "image/svg+xml" in r_svgz.headers["content-type"]
        assert "<circle" in r_svgz.text

        # Root index.html fallback repo
        r_static = client.get("/site/phiarchitect/landing.com/")
        assert r_static.status_code == 200
        assert "Landing Root" in r_static.text

        # Unbuilt repo returns 404 with actionable message
        r_unbuilt = client.get("/site/photon-platform/unbuilt/")
        assert r_unbuilt.status_code == 404

        # Path traversal rejected
        r_trav = client.get("/site/geometor/euclid-demo/..%2F..%2Fetc%2Fpasswd")
        assert r_trav.status_code == 404

        # /api/inspect includes site & folio_session
        ins = client.get("/api/inspect", params={"path": str(codex)}).json()
        assert ins["site"]["available"] is True
        assert ins["site"]["url"] == "/site/geometor/euclid-demo/"
        assert ins["folio_session"] is None

        # /api/tree/docsrc includes site_url & per-page site_page_url
        dtree = client.get("/api/tree/docsrc", params={"path": str(codex / "docsrc")}).json()
        assert dtree["site_url"] == "/site/geometor/euclid-demo/"
        idx_pg = next(p for p in dtree["pages"] if p["name"] == "index.rst")
        assert idx_pg["built_rel"] == "index.html"
        assert idx_pg["site_page_url"] == "/site/geometor/euclid-demo/index.html"

        # /api/site/launch target="url"
        launch_res = client.post(
            "/api/site/launch",
            json={"path": str(codex), "target": "url", "subpath": "book1/index.html"},
        ).json()
        assert launch_res["ok"] is True
        assert launch_res["rel_url"] == "/site/geometor/euclid-demo/book1/index.html"


def test_site_and_folio_actions_registration_and_dry_run(tmp_path: Path) -> None:
    cfg, codex, _static_repo = _make_workspace_with_site(tmp_path)
    unbuilt = cfg.projects_dir / "photon-platform" / "unbuilt"
    reg = get_default_registry()

    ctx_codex = determine_context(codex)
    assert "has_site" in ctx_codex.capabilities
    assert "folio_scans" in ctx_codex.capabilities
    codex_ids = {s.id for s in reg.list_for_context(ctx_codex, include_interactive=True)}
    assert {"publish.site", "publish.serve", "publish.folio"}.issubset(codex_ids)

    # Unbuilt repo should NOT offer publish.site or publish.folio, but DOES offer publish.serve
    ctx_unbuilt = determine_context(unbuilt)
    assert "has_site" not in ctx_unbuilt.capabilities
    unbuilt_ids = {s.id for s in reg.list_for_context(ctx_unbuilt, include_interactive=True)}
    assert "publish.site" not in unbuilt_ids
    assert "publish.folio" not in unbuilt_ids
    assert "publish.serve" in unbuilt_ids

    # Dry-run launch helpers
    site_dry = launch_site_viewer(codex, target="app", config=cfg, dry_run=True)
    assert site_dry["ok"] is True
    assert site_dry["rel_url"] == "/site/geometor/euclid-demo/"
    assert "--url" in site_dry["ui_command"]

    folio_dry = launch_folio_viewer(codex, target="app", config=cfg, dry_run=True)
    assert folio_dry["ok"] is True
    assert folio_dry["dry_run"] is True
    assert folio_dry["app_id"] == "org.photon.Folio.geometor.euclid_demo"
    assert folio_dry["url"].startswith("http://127.0.0.1:")

    # Registry dry-run execution
    reg_folio = reg.execute(ctx_codex, "publish.folio", {"target": "app"}, dry_run=True)
    assert reg_folio.ok is True
    assert reg_folio.dry_run is True

    reg_serve = reg.execute(ctx_codex, "publish.serve", {"port": 8010, "build": True}, dry_run=True)
    assert reg_serve.ok is True
    assert "--build" in reg_serve.data["command"]


def test_folio_session_tracking_reuse_and_stop(tmp_path: Path) -> None:
    cfg, codex, _static_repo = _make_workspace_with_site(tmp_path)

    # Pick an ephemeral free port and spawn a tiny dummy TCP listener process
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    listener_code = (
        "import socket, time; "
        f"s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); "
        f"s.bind(('127.0.0.1', {port})); s.listen(5); "
        "time.sleep(30)"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", f"# folio_review stub\n{listener_code}"],
        start_new_session=True,
    )
    try:
        # Wait until listening
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.05)

        # Seed folio_sessions.json with 1 live session + 1 stale dead PID
        cfg.state_dir.mkdir(parents=True, exist_ok=True)
        (cfg.state_dir / "folio_sessions.json").write_text(
            json.dumps(
                {
                    "sessions": [
                        {
                            "repo_root": str(codex.resolve()),
                            "org": "geometor",
                            "name": "euclid-demo",
                            "pid": proc.pid,
                            "port": port,
                            "url": f"http://127.0.0.1:{port}",
                            "started_at": time.time(),
                        },
                        {
                            "repo_root": "/tmp/nonexistent-stale",
                            "org": "geometor",
                            "name": "stale",
                            "pid": 999999,
                            "port": 5099,
                            "url": "http://127.0.0.1:5099",
                            "started_at": 0,
                        },
                    ]
                }
            ),
            encoding="utf-8",
        )

        # Dead session is pruned automatically; live session is returned & reused
        live = list_folio_sessions(config=cfg)
        assert len(live) == 1
        assert live[0]["port"] == port

        reused = launch_folio_viewer(codex, target="url", config=cfg)
        assert reused["ok"] is True
        assert reused["reused"] is True
        assert reused["port"] == port

        # API exposes live session and stops it cleanly
        app = create_app(cfg)
        with TestClient(app) as client:
            sess_resp = client.get("/api/folio/sessions").json()
            assert sess_resp["count"] == 1
            assert sess_resp["sessions"][0]["port"] == port

            ins = client.get("/api/inspect", params={"path": str(codex)}).json()
            assert ins["folio_session"]["port"] == port

            stop_resp = client.post("/api/folio/stop", json={"port": port}).json()
            assert stop_resp["ok"] is True
            assert stop_resp["stopped"] is True

            assert client.get("/api/folio/sessions").json()["count"] == 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=3)
            stop_folio_session(port, config=cfg)


def test_ranger_aligned_bookmarks_and_keymap_ui(tmp_path: Path) -> None:
    from photon_platform.clerk.config import _default_bookmarks

    ws = tmp_path / "PROJECTS"
    bm = _default_bookmarks(ws)
    assert bm["p"] == ws
    assert bm["/"] == Path("/")
    assert bm["r"] == Path("/")
    assert bm["G"] == ws / "geometor"
    assert bm["P"] == ws / "photon-platform"
    assert bm["A"] == ws / "phiarchitect"
    assert bm["W"] == ws / "phi-WORKS"
    assert bm["H"] == ws / "harmonic-resonance"
    # No collision with built-in g-chords (gg, gn, gt, gT, gc)
    assert not ({"g", "n", "t", "T", "c"} & set(bm.keys()))

    cfg, _codex, _static = _make_workspace_with_site(tmp_path)
    app = create_app(cfg)
    with TestClient(app) as client:
        html = client.get("/").text
        assert 'id="status-chord"' in html
        assert "<kbd>wd</kbd>" in html
        assert "<kbd>wf</kbd>" in html
        js_keys = client.get("/static/js/keys.js").text
        assert "clampIndex(" in js_keys
        assert 'jumpSelection("bottom")' in js_keys
        assert 'jumpSelection("top")' in js_keys


def test_open_with_options_and_execution(tmp_path: Path) -> None:
    cfg, codex, _static = _make_workspace_with_site(tmp_path)
    standalone_html = tmp_path / "scratch.html"
    standalone_html.write_text("<html><body>Scratch</body></html>", encoding="utf-8")

    app = create_app(cfg)
    with TestClient(app) as client:
        # 1. HTML file inside built docs/ -> offers clerkd HTTP browser & app window + editor
        built_page = codex / "docs" / "book1" / "index.html"
        r_html = client.get("/api/open/options", params={"path": str(built_page)}).json()
        html_ids = [o["id"] for o in r_html["options"]]
        assert html_ids[:3] == ["site_browser", "site_app", "editor"]
        assert r_html["options"][0]["rel_url"] == "/site/geometor/euclid-demo/book1/index.html"

        # 2. Standalone HTML outside docs/ -> offers browser_file, app_file, editor
        r_free = client.get("/api/open/options", params={"path": str(standalone_html)}).json()
        free_ids = [o["id"] for o in r_free["options"]]
        assert free_ids[:3] == ["browser_file", "app_file", "editor"]

        # 3. RST file with compiled built HTML counterpart -> offers editor + built site views
        rst_page = codex / "docsrc" / "book1" / "index.rst"
        r_rst = client.get("/api/open/options", params={"path": str(rst_page)}).json()
        rst_ids = [o["id"] for o in r_rst["options"]]
        assert "editor" in rst_ids
        assert "site_app" in rst_ids
        assert "site_browser" in rst_ids

        # 4. Codex repo directory -> offers built site, folio viewer, terminal, editor, svxiv
        r_dir = client.get("/api/open/options", params={"path": str(codex)}).json()
        dir_ids = [o["id"] for o in r_dir["options"]]
        assert {"site_app", "site_browser", "folio_app", "terminal", "editor", "svxiv"}.issubset(
            dir_ids
        )

        # 5. Dry-run execution via option_id and custom_cmd
        res_site = client.post(
            "/api/open",
            json={"path": str(built_page), "option_id": "site_app", "dry_run": True},
        ).json()
        assert res_site["ok"] is True
        assert res_site["rel_url"] == "/site/geometor/euclid-demo/book1/index.html"

        res_custom = client.post(
            "/api/open",
            json={"path": str(standalone_html), "custom_cmd": "firefox --new-window", "dry_run": True},
        ).json()
        assert res_custom["ok"] is True
        assert res_custom["command"] == ["firefox", "--new-window", str(standalone_html.resolve())]

        # 6. Audio files always open mpv with a visible GUI window (never headless)
        wav = tmp_path / "mix.wav"
        wav.write_bytes(b"RIFF")
        res_audio = client.post(
            "/api/open",
            json={"path": str(wav), "option_id": "mpv", "dry_run": True},
        ).json()
        assert res_audio["ok"] is True
        assert "--force-window=yes" in res_audio["command"]
        assert "--player-operation-mode=pseudo-gui" in res_audio["command"]

        res_audio_def = client.post(
            "/api/open",
            json={"path": str(wav), "mode": "default", "dry_run": True},
        ).json()
        assert res_audio_def["ok"] is True
        assert "--force-window=yes" in res_audio_def["command"]

        js_state = client.get("/static/js/state.js").text
        js_gallery = client.get("/static/js/views/gallery.js").text
        assert "stopEmbeddedMedia(" in js_state
        assert "controls autoplay" not in js_gallery
