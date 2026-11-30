"""Tests for Clerk configuration, 6-level context, AI process routing, and SQLite census."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from click.testing import CliRunner

from photon_platform.clerk.census import (
    CensusStore,
    inspect_node,
    scan_repo,
    sweep_workspace,
)
from photon_platform.clerk.clerk import cli
from photon_platform.clerk.config import (
    load_config,
    load_openers,
    load_services,
    resolve_opener,
)
from photon_platform.clerk.context import (
    classify_file_kind,
    determine_context,
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def _init_git_repo(repo_dir: Path, branch: str = "main") -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    _git(repo_dir, "init", "-b", branch)
    _git(repo_dir, "config", "user.name", "Test User")
    _git(repo_dir, "config", "user.email", "test@example.com")


def _commit_all(repo_dir: Path, msg: str = "init") -> None:
    _git(repo_dir, "add", ".")
    _git(repo_dir, "commit", "-m", msg)


def _build_synthetic_workspace(tmp_path: Path) -> Path:
    """Create a realistic multi-org workspace with codex, code, studio, and CAD projects."""
    ws = tmp_path / "PROJECTS"
    geometor = ws / "geometor"
    photon = ws / "photon-platform"
    phi_works = ws / "phi-WORKS"
    geometor.mkdir(parents=True)
    photon.mkdir(parents=True)
    phi_works.mkdir(parents=True)

    # Org-level uv workspace manifest (must NOT turn org into a repo)
    (geometor / "pyproject.toml").write_text(
        '[project]\nname = "geometor-workspace"\nversion = "0.1.0"\n'
        '[tool.uv.workspace]\nmembers = ["model"]\n',
        encoding="utf-8",
    )
    (geometor / "todos").mkdir()
    (geometor / "todos" / "org_task.rst").write_text("Org Todo\n========\n", encoding="utf-8")

    # 1. Book Codex repo (fresh docs, folio scans, reviews, press shelf entry, clean git)
    euclid = geometor / "euclid"
    _init_git_repo(euclid)
    (euclid / "pyproject.toml").write_text(
        '[project]\nname = "geometor-euclid"\nversion = "0.3.0"\ndescription = "Euclid Codex"\n',
        encoding="utf-8",
    )
    (euclid / "docsrc" / "heath").mkdir(parents=True)
    (euclid / "docsrc" / "conf.py").write_text("project = 'euclid'\n", encoding="utf-8")
    (euclid / "docsrc" / "heath" / "index.rst").write_text(
        ":layout: book\n:book_title: Elements\n:author: Euclid\n\nElements\n========\n",
        encoding="utf-8",
    )
    (euclid / "docsrc" / "_static").mkdir(parents=True)
    (euclid / "docsrc" / "_static" / "medallion.svg").write_text("<svg/>", encoding="utf-8")
    (euclid / "docsrc" / "log" / "26.320-120000").mkdir(parents=True)
    (euclid / "docsrc" / "todos").mkdir(parents=True)
    (euclid / "docsrc" / "todos" / "check_plate.rst").write_text("Check\n=====\n", encoding="utf-8")
    (euclid / "resources" / "heath").mkdir(parents=True)
    (euclid / "resources" / "heath" / "folio_map.json").write_text("{}", encoding="utf-8")
    (euclid / "resources" / "heath" / "persons.json").write_text("{}", encoding="utf-8")
    (euclid / "resources" / "heath" / "0001.png").write_bytes(b"\x89PNG")
    (euclid / "resources" / "heath" / "0001.rst").write_text("Folio 1\n", encoding="utf-8")
    (euclid / "resources" / "heath" / "folio_reviews.json").write_text(
        json.dumps({"reviews": {"0001": {"status": "verified"}, "0002": {"status": "needs_fix"}}}),
        encoding="utf-8",
    )
    (euclid / "docs").mkdir()
    (euclid / "docs" / "index.html").write_text("<html>ok</html>", encoding="utf-8")
    # Ensure docs/index.html is strictly newer than docsrc/
    future = time.time() + 10
    os.utime(euclid / "docs" / "index.html", (future, future))
    _commit_all(euclid, "Initial euclid codex")
    _git(euclid, "tag", "v0.3.0")

    # Press shelf metadata for geometor/euclid
    shelf_dir = geometor / "press" / "resources"
    shelf_dir.mkdir(parents=True)
    (shelf_dir / "shelf.yaml").write_text(
        "repos:\n  - repo: euclid\n    series: fontes\n    stage: stage_4_codex_live\n",
        encoding="utf-8",
    )

    # 2. Python Engine repo (uv member, dirty, feature branch, stale docs)
    model = geometor / "model"
    _init_git_repo(model, branch="main")
    (model / "pyproject.toml").write_text(
        '[project]\nname = "geometor-model"\ndescription = "Symbolic geometry"\n',
        encoding="utf-8",
    )
    (model / "src" / "geometor" / "model").mkdir(parents=True)
    (model / "src" / "geometor" / "model" / "__init__.py").write_text(
        '__version__ = "1.2.3"\n', encoding="utf-8"
    )
    (model / "tests").mkdir()
    (model / "tests" / "test_model.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    (model / "docsrc").mkdir()
    (model / "docsrc" / "conf.py").write_text("project = 'model'\n", encoding="utf-8")
    (model / "docsrc" / "index.rst").write_text("Model\n=====\n", encoding="utf-8")
    (model / "docs").mkdir()
    (model / "docs" / "index.html").write_text("<html>old</html>", encoding="utf-8")
    old = time.time() - 60
    os.utime(model / "docs" / "index.html", (old, old))
    _commit_all(model, "Initial model")
    _git(model, "switch", "-c", "feature/conics")
    (model / "src" / "geometor" / "model" / "conics.py").write_text("# wip\n", encoding="utf-8")

    # 3. Tool + MCP + Studio repo under photon-platform (missing built docs)
    studio = photon / "studio"
    _init_git_repo(studio)
    (studio / "pyproject.toml").write_text(
        '[project]\nname = "photon-platform-studio"\nversion = "0.4.0"\n'
        '[project.scripts]\nstudio-mcp = "photon_platform.studio.mcp_server:main"\n',
        encoding="utf-8",
    )
    (studio / "src" / "photon_platform" / "studio").mkdir(parents=True)
    (studio / "src" / "photon_platform" / "studio" / "__init__.py").write_text(
        '__version__ = "0.4.0"\n', encoding="utf-8"
    )
    (studio / "skills").mkdir()
    (studio / "docsrc").mkdir()
    (studio / "docsrc" / "conf.py").write_text("project = 'studio'\n", encoding="utf-8")
    (studio / "videos" / "ep01").mkdir(parents=True)
    (studio / "videos" / "STUDIO.md").write_text("# Studio\n", encoding="utf-8")
    (studio / "videos" / "ep01" / "script.scr").write_text("SCENE 1\n", encoding="utf-8")
    (studio / "videos" / "ep01" / "youtube.json").write_text(
        json.dumps({"long_id": "abc123"}), encoding="utf-8"
    )
    _commit_all(studio, "Initial studio")

    # 4. Non-git CAD project under phi-WORKS
    caddy = phi_works / "caddy"
    caddy.mkdir(parents=True)
    (caddy / "frame.FCStd").write_bytes(b"PK\x03\x04")

    return ws


def test_config_loaders_and_opener_resolution(tmp_path: Path) -> None:
    """Verify TOML config, custom opener precedence, and service specs."""
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    (cfg_dir / "config.toml").write_text(
        f'[paths]\nprojects_dir = "{tmp_path / "PROJECTS"}"\n'
        f'cache_dir = "{tmp_path / "cache"}"\n'
        f'state_dir = "{tmp_path / "state"}"\n'
        '[server]\nport = 8888\n'
        '[bookmarks]\nX = "/tmp/custom"\n',
        encoding="utf-8",
    )
    (cfg_dir / "openers.toml").write_text(
        '[[rules]]\nname = "custom-scr"\nextensions = ["scr"]\ncommand = ["nvim", "+1"]\nterminal = true\n',
        encoding="utf-8",
    )
    (cfg_dir / "services.toml").write_text(
        '[services.phi-works]\ntitle = "phi-WORKS"\ncommand = ["works"]\nport = 5001\n',
        encoding="utf-8",
    )

    cfg = load_config(cfg_dir)
    assert cfg.server_port == 8888
    assert cfg.bookmarks["X"] == Path("/tmp/custom")
    assert cfg.census_db_path == tmp_path / "cache" / "census.sqlite"

    openers = load_openers(cfg)
    assert openers[0].name == "custom-scr"
    assert resolve_opener(Path("demo.scr"), cfg).name == "custom-scr"
    assert resolve_opener(Path("plate.svg"), cfg).name == "svxiv"
    assert resolve_opener(Path("clip.mp4"), cfg).name == "mpv"
    assert resolve_opener(Path("part.FCStd"), cfg).name == "cad"
    assert resolve_opener(Path("README.rst"), cfg).name == "editor"

    services = {s.id: s for s in load_services(cfg)}
    assert "clerkd" in services and services["clerkd"].port == 8888
    assert "phi-works" in services and services["phi-works"].url == "http://127.0.0.1:5001"


def test_six_level_context_archetypes_and_process_routing(tmp_path: Path) -> None:
    """Verify all 6 NodeLevels, non-git CAD detection, file kinds, and AI process router."""
    ws = _build_synthetic_workspace(tmp_path)

    # Level 0: arbitrary OS directory outside PROJECTS
    outside = tmp_path / "Downloads"
    outside.mkdir()
    ctx_fs = determine_context(outside)
    assert ctx_fs.level == "filesystem"
    assert ctx_fs.is_project is False
    assert ctx_fs.org_name is None

    # Level 1: workspace root
    ctx_ws = determine_context(ws)
    assert ctx_ws.level == "workspace"
    assert ctx_ws.workspace_root == ws.resolve()

    # Level 2: org root (with org-level pyproject.toml workspace)
    ctx_org = determine_context(ws / "geometor")
    assert ctx_org.level == "org"
    assert ctx_org.org_name == "geometor"
    assert ctx_org.is_project is False

    # Level 3: codex repo root
    ctx_codex = determine_context(ws / "geometor" / "euclid")
    assert ctx_codex.level == "repo"
    assert ctx_codex.archetype == "codex"
    assert "book_codex" in ctx_codex.capabilities
    assert "folio_scans" in ctx_codex.capabilities
    assert "scriptorium-codex" in ctx_codex.governing_skills
    assert "publish" in ctx_codex.companion_mcp_servers
    assert ctx_codex.is_dirty is False

    # Level 4: subtree inside engine repo (dirty + feature branch + stale docs)
    ctx_sub = determine_context(ws / "geometor" / "model" / "src" / "geometor" / "model")
    assert ctx_sub.level == "subtree"
    assert ctx_sub.subtree == "src"
    assert ctx_sub.is_src is True
    assert ctx_sub.archetype == "code"
    assert "uv_member" in ctx_sub.capabilities
    assert "geometor-construct" in ctx_sub.governing_skills
    assert ctx_sub.git_branch == "feature/conics"
    assert ctx_sub.is_dirty is True
    assert "dirty_working_tree" in ctx_sub.health_flags

    # Level 5: file inside codex
    folio_png = ws / "geometor" / "euclid" / "resources" / "heath" / "0001.png"
    ctx_file = determine_context(folio_png)
    assert ctx_file.level == "file"
    assert ctx_file.file_kind == "folio_scan"
    assert ctx_file.subtree == "resources"
    assert ctx_file.repo_name == "euclid"

    # Non-git CAD project under phi-WORKS
    ctx_cad = determine_context(ws / "phi-WORKS" / "caddy")
    assert ctx_cad.level == "repo"
    assert ctx_cad.is_project is True
    assert ctx_cad.archetype == "cad"
    assert "has_cad" in ctx_cad.capabilities
    assert "ingetrazo" in ctx_cad.companion_mcp_servers

    # Semantic file kinds
    assert classify_file_kind(Path("0003.g1.svg")) == "folio_svg"
    assert classify_file_kind(Path("medallion.svg")) == "medallion_svg"
    assert classify_file_kind(Path("script.scr")) == "studio_script"
    assert classify_file_kind(Path("tracks.csv")) == "music_manifest"
    assert classify_file_kind(Path("part.FCStd")) == "cad_model"


def test_census_sqlite_cache_invalidation_and_sweep_filters(tmp_path: Path) -> None:
    """Verify cold scan, warm SQLite cache hit, automatic mtime invalidation, and filters."""
    ws = _build_synthetic_workspace(tmp_path)
    cfg = load_config(tmp_path / "empty_cfg")
    cfg = type(cfg)(
        projects_dir=ws,
        config_dir=tmp_path / "cfg",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )

    # First sweep populates SQLite cache
    cold = sweep_workspace(workspace_root=ws, config=cfg)
    assert cold.total_repos == 4
    assert cold.cache_hits == 0
    assert cold.cache_misses == 4
    assert cold.dirty_count == 1
    assert cold.non_main_count == 1
    assert cold.stale_docs_count == 1
    assert cold.missing_docs_count == 1

    by_name = {r.name: r for r in cold.repos}
    assert by_name["euclid"].press_series == "fontes"
    assert by_name["euclid"].press_stage == "stage_4_codex_live"
    assert by_name["euclid"].folio_review_stats == {"verified": 1, "needs_fix": 1}
    assert by_name["euclid"].latest_tag == "v0.3.0"
    assert by_name["euclid"].latest_log_date == "26.320-120000"
    assert by_name["model"].version == "1.2.3"
    assert by_name["model"].docs_status == "stale"
    assert by_name["studio"].docs_status == "missing"
    assert by_name["studio"].video_package_count == 1
    assert by_name["studio"].youtube_published_count == 1
    assert "mcp_server" in by_name["studio"].capabilities

    # Second sweep should be 100% cache hit
    warm = sweep_workspace(workspace_root=ws, config=cfg)
    assert warm.cache_hits == 4
    assert warm.cache_misses == 0

    # Mutate euclid's pyproject.toml -> only euclid invalidates!
    pfile = ws / "geometor" / "euclid" / "pyproject.toml"
    pfile.write_text(
        '[project]\nname = "geometor-euclid"\nversion = "0.3.1"\ndescription = "Updated"\n',
        encoding="utf-8",
    )
    os.utime(pfile, (time.time() + 5, time.time() + 5))
    after_edit = sweep_workspace(workspace_root=ws, config=cfg)
    assert after_edit.cache_hits == 3
    assert after_edit.cache_misses == 1
    assert {r.name: r for r in after_edit.repos}["euclid"].version == "0.3.1"

    # Filter checks (euclid is now dirty too after editing pyproject.toml above)
    dirty_only = sweep_workspace(workspace_root=ws, dirty=True, config=cfg)
    assert [r.name for r in dirty_only.repos] == ["euclid", "model"]

    missing_docs = sweep_workspace(workspace_root=ws, missing_docs=True, config=cfg)
    assert [r.name for r in missing_docs.repos] == ["studio"]

    stale_docs = sweep_workspace(workspace_root=ws, stale_docs=True, config=cfg)
    assert [r.name for r in stale_docs.repos] == ["model"]

    codices = sweep_workspace(workspace_root=ws, org="geometor", archetype="codex", config=cfg)
    assert [r.name for r in codices.repos] == ["euclid"]

    # inspect_node across levels
    ws_rep = inspect_node(ws, config=cfg)
    assert ws_rep["context"]["level"] == "workspace"
    assert ws_rep["workspace"]["total_repos"] == 4

    repo_rep = inspect_node(ws / "geometor" / "euclid", config=cfg)
    assert repo_rep["repo"]["name"] == "euclid"
    assert repo_rep["repo"]["press_series"] == "fontes"

    # Direct scan_repo & CensusStore sanity
    snap = scan_repo(ws / "geometor" / "euclid")
    assert snap.archetype == "codex"
    assert CensusStore(cfg.census_db_path).load_all()


def test_cli_status_and_sweep_json(tmp_path: Path, monkeypatch) -> None:
    """Exercise `clerk status --json` and `clerk sweep --json` via Click CliRunner."""
    ws = _build_synthetic_workspace(tmp_path)
    monkeypatch.setenv("CLERK_PROJECTS_DIR", str(ws))
    monkeypatch.setenv("CLERK_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("CLERK_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("CLERK_CONFIG_DIR", str(tmp_path / "cfg"))

    runner = CliRunner()
    res_status = runner.invoke(cli, ["status", str(ws / "geometor" / "euclid"), "--json"])
    assert res_status.exit_code == 0, res_status.output
    data = json.loads(res_status.output)
    assert data["context"]["archetype"] == "codex"
    assert data["repo"]["latest_tag"] == "v0.3.0"

    res_sweep = runner.invoke(cli, ["sweep", "--dirty", "--json"])
    assert res_sweep.exit_code == 0, res_sweep.output
    sweep_data = json.loads(res_sweep.output)
    assert sweep_data["matched_repos"] == 1
    assert sweep_data["repos"][0]["name"] == "model"


def test_incremental_docs_freshness_uses_build_markers(tmp_path: Path) -> None:
    """Incremental Sphinx builds update `.buildinfo`/`objects.inv` even when `index.html` is unchanged."""
    repo = tmp_path / "demo"
    (repo / "docsrc" / "sub").mkdir(parents=True)
    (repo / "docs").mkdir(parents=True)

    t_base = time.time() - 100.0
    idx_rst = repo / "docsrc" / "index.rst"
    sub_rst = repo / "docsrc" / "sub" / "page.rst"
    idx_html = repo / "docs" / "index.html"
    buildinfo = repo / "docs" / ".buildinfo"

    idx_rst.write_text("Demo\n====\n", encoding="utf-8")
    idx_html.write_text("<html></html>", encoding="utf-8")
    os.utime(idx_rst, (t_base, t_base))
    os.utime(idx_html, (t_base + 5, t_base + 5))

    # Subpage modified after index.html -> stale before rebuild
    sub_rst.write_text("Sub\n===\n", encoding="utf-8")
    os.utime(sub_rst, (t_base + 20, t_base + 20))
    assert scan_repo(repo).docs_status == "stale"

    # Incremental Sphinx build finishes: `.buildinfo` updated while `index.html` stays older
    buildinfo.write_text("sphinx", encoding="utf-8")
    os.utime(buildinfo, (t_base + 40, t_base + 40))
    assert scan_repo(repo).docs_status == "fresh"

    # Editing subpage again after `.buildinfo` -> stale again
    os.utime(sub_rst, (t_base + 60, t_base + 60))
    assert scan_repo(repo).docs_status == "stale"
