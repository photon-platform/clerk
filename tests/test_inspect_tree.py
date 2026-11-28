"""Unit and FastAPI integration tests for ``src/`` and ``docsrc/`` tree explorers."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from photon_platform.clerk.config import ClerkConfig
from photon_platform.clerk.inspect_tree import (
    inspect_docsrc_tree,
    inspect_repo_subtrees,
    inspect_src_tree,
)
from photon_platform.clerk.server.app import create_app


def _make_sample_repo(tmp_path: Path) -> tuple[ClerkConfig, Path]:
    ws = tmp_path / "PROJECTS"
    repo = ws / "geometor" / "demo_pkg"
    pkg = repo / "src" / "geometor" / "demo_pkg"
    sub = pkg / "geom"
    sub.mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)
    (repo / "docsrc" / "book_i").mkdir(parents=True)
    (repo / "docsrc" / "todos").mkdir(parents=True)
    (repo / "docs").mkdir(parents=True)

    (repo / "pyproject.toml").write_text(
        '[project]\nname = "demo-pkg"\nversion = "0.1.0"\n'
        '[project.scripts]\ndemo-cli = "geometor.demo_pkg.cli:main"\n',
        encoding="utf-8",
    )
    (pkg / "__init__.py").write_text('"""Demo package root."""\n__version__ = "0.1.0"\n', encoding="utf-8")
    (pkg / "cli.py").write_text(
        '"""Command line entry."""\nfrom .geom import core\nimport sys\n\ndef main():\n    """Run CLI."""\n    return core.Point()\n',
        encoding="utf-8",
    )
    (sub / "core.py").write_text(
        '"""Core primitives."""\n\nclass Point:\n    """A 2D point."""\n    def norm(self):\n        return 1\n',
        encoding="utf-8",
    )
    (repo / "tests" / "test_core.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    (repo / "docsrc" / "index.rst").write_text(
        ":layout: book\n:book_title: Demo Codex\n\n"
        "==========\nDemo Codex\n==========\n\n"
        "An introductory geometric treatise.\n\n"
        ".. image:: diagram.svg\n\n"
        ".. toctree::\n   :maxdepth: 2\n\n   book_i/index\n   intro\n   todos/index\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "intro.rst").write_text(
        "Introduction\n============\n\nWelcome to the geometry explorer.\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "diagram.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="20"/></svg>',
        encoding="utf-8",
    )
    (repo / "docsrc" / "book_i" / "index.rst").write_text(
        ":layout: book\n\nBook I — Fundamentals\n=====================\n\nFoundational propositions.\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "todos" / "index.rst").write_text(
        "Tasks\n=====\n\nOpen work.\n",
        encoding="utf-8",
    )
    (repo / "docs" / "index.html").write_text("<html></html>", encoding="utf-8")

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)

    cfg = ClerkConfig(
        projects_dir=ws,
        config_dir=tmp_path / "cfg",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    return cfg, repo


def test_inspect_src_tree_unwraps_namespace_and_indexes_symbols(tmp_path: Path) -> None:
    _cfg, repo = _make_sample_repo(tmp_path)
    tree = inspect_src_tree(repo / "src", repo_root=repo)

    assert tree["unwrapped"] is True
    assert tree["package_dotted"] == "geometor.demo_pkg"
    assert tree["totals"]["modules"] == 3
    assert tree["totals"]["classes"] == 1
    assert tree["totals"]["functions"] == 1
    assert tree["totals"]["tests"] == 1
    assert tree["scripts"] == [{"name": "demo-cli", "target": "geometor.demo_pkg.cli:main"}]

    sym_names = {s["name"] for s in tree["symbols"]}
    assert {"Point", "main"} <= sym_names

    cli_mod = next(m for p in tree["packages"] for m in p["modules"] if m["name"] == "cli.py")
    assert ".geom" in cli_mod["imports_local"]
    assert "sys" in cli_mod["imports_external"]


def test_inspect_docsrc_tree_extracts_titles_toctree_and_plates(tmp_path: Path) -> None:
    _cfg, repo = _make_sample_repo(tmp_path)
    tree = inspect_docsrc_tree(repo / "docsrc", repo_root=repo)

    assert tree["title"] == "Demo Codex"
    assert tree["layout"] == "book"
    assert tree["totals"]["sections"] == 2
    assert tree["totals"]["svgs"] == 1

    # toctree order places book_i ahead of todos
    sec_names = [s["name"] for s in tree["sections"]]
    assert sec_names == ["book_i", "todos"]
    assert tree["sections"][0]["title"] == "Book I — Fundamentals"

    idx_page = tree["pages"][0]
    assert idx_page["is_index"] is True
    assert idx_page["built_html"] is not None
    assert len(idx_page["image_refs"]) == 1


def test_tree_api_endpoints_and_repo_subtrees(tmp_path: Path) -> None:
    cfg, repo = _make_sample_repo(tmp_path)
    subtrees = inspect_repo_subtrees(repo)
    names = [s["name"] for s in subtrees]
    assert "src" in names
    assert "docsrc" in names
    assert "tests" in names

    app = create_app(cfg)
    with TestClient(app) as client:
        ins = client.get("/api/inspect", params={"path": str(repo)}).json()
        assert any(s["name"] == "src" for s in ins["subtrees"])
        assert any(s["name"] == "docsrc" for s in ins["subtrees"])

        src_resp = client.get("/api/tree/src", params={"path": str(repo / "src")})
        assert src_resp.status_code == 200
        assert src_resp.json()["package_dotted"] == "geometor.demo_pkg"

        doc_resp = client.get("/api/tree/docsrc", params={"path": str(repo / "docsrc")})
        assert doc_resp.status_code == 200
        assert doc_resp.json()["title"] == "Demo Codex"
