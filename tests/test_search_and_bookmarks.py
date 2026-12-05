"""Tests for Phase 3: fuzzy quick finder, ripgrep content search, and persistent bookmarks."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from photon_platform.clerk.config import (
    ClerkConfig,
    delete_user_bookmark,
    load_config,
    save_user_bookmark,
)
from photon_platform.clerk.search import fuzzy_score, grep_content, search_files_and_repos
from photon_platform.clerk.server.app import create_app


def _make_search_workspace(tmp_path: Path) -> tuple[ClerkConfig, Path]:
    ws = tmp_path / "PROJECTS"
    repo_a = ws / "geometor" / "euclid-demo"
    (repo_a / ".git").mkdir(parents=True)
    (repo_a / "src" / "geometor").mkdir(parents=True)
    (repo_a / "docsrc" / "book1").mkdir(parents=True)
    (repo_a / "src" / "geometor" / "triangle.py").write_text(
        "def construct_equilateral():\n    return 'golden_ratio_marker'\n",
        encoding="utf-8",
    )
    (repo_a / "docsrc" / "book1" / "prop01.rst").write_text(
        "Proposition 1\n=============\n\nConstruct an equilateral triangle.\n",
        encoding="utf-8",
    )

    repo_b = ws / "photon-platform" / "publish"
    (repo_b / ".git").mkdir(parents=True)
    (repo_b / "README.md").write_text("# Publish\nSphinx codex compiler.\n", encoding="utf-8")

    cfg = ClerkConfig(
        projects_dir=ws,
        config_dir=tmp_path / "config",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    return cfg, repo_a


def test_fuzzy_score_ranking() -> None:
    assert fuzzy_score("euclid", "euclid") > fuzzy_score("euclid", "euclid-demo")
    assert fuzzy_score("euclid", "euclid-demo") > fuzzy_score("euclid", "geometor/euclid-demo")
    assert fuzzy_score("trpy", "triangle.py") > 0
    assert fuzzy_score("zzz", "triangle.py") == 0


def test_quick_search_and_grep_endpoints(tmp_path: Path) -> None:
    cfg, repo_a = _make_search_workspace(tmp_path)

    # Direct search helper checks
    qres = search_files_and_repos("euclid", scope_path=repo_a, config=cfg)
    assert any(r["slug"] == "geometor/euclid-demo" for r in qres["repos"])
    fres = search_files_and_repos("triangle", scope_path=repo_a, config=cfg)
    assert any(f["name"] == "triangle.py" for f in fres["files"])

    gres = grep_content("golden_ratio_marker", scope_path=repo_a)
    assert gres["total"] == 1
    assert gres["matches"][0]["name"] == "triangle.py"
    assert gres["matches"][0]["line"] == 2

    # Filtered glob grep
    gres_rst = grep_content("equilateral", scope_path=repo_a, glob="*.rst")
    assert gres_rst["total"] == 1
    assert gres_rst["matches"][0]["name"] == "prop01.rst"

    # HTTP API routes
    app = create_app(cfg)
    with TestClient(app) as client:
        r_quick = client.get("/api/search/quick", params={"q": "tri", "path": str(repo_a)})
        assert r_quick.status_code == 200
        body = r_quick.json()
        assert any(f["name"] == "triangle.py" for f in body["files"])

        r_grep = client.get(
            "/api/search/grep",
            params={"q": "golden_ratio_marker", "path": str(repo_a), "glob": "*.py"},
        )
        assert r_grep.status_code == 200
        gbody = r_grep.json()
        assert gbody["total"] == 1
        assert gbody["matches"][0]["line"] == 2
        assert gbody["matches"][0]["col"] > 1


def test_persistent_bookmarks_crud_and_reserved_keys(tmp_path: Path) -> None:
    cfg, repo_a = _make_search_workspace(tmp_path)

    # Reserved g-chords are rejected
    for reserved in ("g", "n", "t", "T", "c"):
        bad = save_user_bookmark(reserved, repo_a, config=cfg)
        assert bad["ok"] is False

    # Multi-char key rejected
    assert save_user_bookmark("ab", repo_a, config=cfg)["ok"] is False

    # Valid custom bookmark persists to bookmarks.toml and survives load_config
    saved = save_user_bookmark("e", repo_a, config=cfg)
    assert saved["ok"] is True
    assert saved["bookmarks"]["e"] == str(repo_a.resolve())
    assert (cfg.config_dir / "bookmarks.toml").is_file()

    reloaded = load_config(config_dir=cfg.config_dir)
    assert reloaded.bookmarks["e"] == repo_a.resolve()

    # HTTP API round-trip
    app = create_app(cfg)
    with TestClient(app) as client:
        r_cfg = client.get("/api/config").json()
        assert r_cfg["config"]["bookmarks"]["e"] == str(repo_a.resolve())

        r_set = client.post("/api/bookmarks", json={"key": "z", "path": str(repo_a / "docsrc")})
        assert r_set.status_code == 200
        assert r_set.json()["ok"] is True
        assert r_set.json()["bookmarks"]["z"] == str((repo_a / "docsrc").resolve())

        r_del = client.delete("/api/bookmarks/z")
        assert r_del.status_code == 200
        assert r_del.json()["removed"] is True
        assert "z" not in r_del.json()["bookmarks"]

    rem = delete_user_bookmark("e", config=cfg)
    assert rem["removed"] is True
    assert "e" not in rem["bookmarks"]
