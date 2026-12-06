"""Tests for Clerk's declarative ActionRegistry, built-ins, adapters, and CLI."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from click.testing import CliRunner
from photon_platform.clerk.actions.registry import (
    get_default_registry,
    validate_against_schema,
)
from photon_platform.clerk.clerk import cli
from photon_platform.clerk.context import determine_context


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _make_codex_repo(tmp_path: Path) -> Path:
    ws = tmp_path / "PROJECTS"
    org = ws / "geometor"
    repo = org / "demo-codex"
    _init_repo(repo)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "geometor-demo-codex"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    (repo / "CHANGELOG.rst").write_text(
        "changelog\n=========\n\n0.1.0\n-----\n*2026-11-25*\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "book1").mkdir(parents=True)
    (repo / "docsrc" / "conf.py").write_text("project = 'demo'\n", encoding="utf-8")
    (repo / "docsrc" / "book1" / "index.rst").write_text(
        ":layout: book\n:book_title: Demo\n\nDemo\n====\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "todos").mkdir(parents=True)
    (repo / "docsrc" / "todos" / "task1.rst").write_text(
        ":order: 1\n\nFix Plates\n==========\n",
        encoding="utf-8",
    )
    (repo / "resources" / "book1").mkdir(parents=True)
    (repo / "resources" / "book1" / "folio_map.json").write_text("{}", encoding="utf-8")
    (repo / "src" / "geometor" / "demo_codex").mkdir(parents=True)
    (repo / "src" / "geometor" / "demo_codex" / "__init__.py").write_text(
        '__version__ = "0.1.0"\n', encoding="utf-8"
    )
    (repo / "tests").mkdir()
    (repo / "tests" / "test_ok.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    return repo


def test_schema_validation_edge_cases() -> None:
    """Validate required fields, types, bool-vs-int distinction, and enums."""
    schema = {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "max_mb": {"type": "integer"},
            "theme": {"type": "string", "enum": ["dark", "light"]},
        },
        "required": ["title"],
    }
    assert validate_against_schema(schema, {"title": "ok", "max_mb": 10, "theme": "dark"}) == []
    assert any("title" in e for e in validate_against_schema(schema, {}))
    assert any("integer" in e for e in validate_against_schema(schema, {"title": "ok", "max_mb": True}))
    assert any("enum" in e or "one of" in e for e in validate_against_schema(schema, {"title": "ok", "theme": "neon"}))


def test_context_action_filtering_and_execution(tmp_path: Path) -> None:
    """Verify contextual action matching, interactive gating, and built-in/adapter runs."""
    repo = _make_codex_repo(tmp_path)
    reg = get_default_registry()

    ctx_repo = determine_context(repo)
    all_ids = {s.id for s in reg.list_for_context(ctx_repo, include_interactive=True)}
    non_int_ids = {s.id for s in reg.list_for_context(ctx_repo, include_interactive=False)}

    assert {"git.status_diff", "git.large_files", "curate.rollup_check", "clerk.log"}.issubset(
        non_int_ids
    )
    assert {"publish.build", "publish.epub", "publish.folio_links", "dev.pytest", "dev.ruff"}.issubset(
        non_int_ids
    )
    assert "media.images.view" in all_ids
    assert "media.images.view" not in non_int_ids

    # Non-interactive safety gate blocks GUI actions
    blocked = reg.execute(ctx_repo, "media.images.view", allow_interactive=False)
    assert blocked.ok is False
    assert "interactive" in (blocked.error or "").lower()

    # Git status, branches, large files, rollup check
    st = reg.execute(ctx_repo, "git.status_diff")
    assert st.ok is True and st.data["status_lines"]

    br = reg.execute(ctx_repo, "git.branches")
    assert br.ok is True and br.data["active"] == "main"

    lf = reg.execute(ctx_repo, "git.large_files", {"max_mb": 1})
    assert lf.ok is True and lf.data["oversized"] == []

    # Create a >1 MiB file to trigger large_files guard
    big = repo / "big.bin"
    big.write_bytes(b"0" * (1024 * 1024 + 64))
    lf_hit = reg.execute(ctx_repo, "git.large_files", {"max_mb": 1})
    assert lf_hit.ok is False and lf_hit.data["oversized"][0]["path"] == "big.bin"
    big.unlink()

    rc = reg.execute(ctx_repo, "curate.rollup_check")
    assert rc.data["version"] == "0.1.0"
    assert rc.data["changelog_version"] == "0.1.0"
    assert rc.ok is False  # on main + docs missing

    # clerk.log dry-run + real
    log_dry = reg.execute(ctx_repo, "clerk.log", {"title": "Dry Test"}, dry_run=True)
    assert log_dry.ok is True and log_dry.dry_run is True
    log_real = reg.execute(ctx_repo, "clerk.log", {"title": "Phase 2 Milestone", "tags": ["clerk"]})
    assert log_real.ok is True
    assert Path(log_real.data["log_file"]).is_file()

    # clerk.track
    tr = reg.execute(ctx_repo, "clerk.track")
    assert tr.ok is True and tr.data["total"] == 1
    assert tr.data["items"][0]["summary"] == "Fix Plates"

    # External adapters dry-run
    pb_dry = reg.execute(ctx_repo, "publish.build", {"clean": True}, dry_run=True)
    assert pb_dry.ok is True and "--clean" in pb_dry.data["command"]

    # Org-level clerk.init dry-run
    ctx_org = determine_context(repo.parent)
    init_dry = reg.execute(
        ctx_org, "clerk.init", {"project_name": "new-book", "archetype": "codex"}, dry_run=True
    )
    assert init_dry.ok is True and init_dry.data["archetype"] == "codex"


def test_cli_actions_and_do_json(tmp_path: Path) -> None:
    """Exercise `clerk actions --json` and `clerk do --json` via Click CliRunner."""
    repo = _make_codex_repo(tmp_path)
    runner = CliRunner()

    res_list = runner.invoke(cli, ["actions", str(repo), "--no-interactive", "--json"])
    assert res_list.exit_code == 0, res_list.output
    payload = json.loads(res_list.output)
    assert payload["archetype"] == "codex"
    assert any(a["id"] == "publish.build" for a in payload["actions"])

    res_do = runner.invoke(
        cli,
        [
            "do",
            "clerk.log",
            str(repo),
            "--param",
            "title=CLI Log",
            "--dry-run",
            "--json",
        ],
    )
    assert res_do.exit_code == 0, res_do.output
    do_data = json.loads(res_do.output)
    assert do_data["ok"] is True and do_data["dry_run"] is True


def test_action_hierarchy_metadata_safety_and_recommendations(tmp_path: Path) -> None:
    """Verify normalized domain groups, repo-level trash guard, and /api/actions recommendations."""
    from fastapi.testclient import TestClient
    from photon_platform.clerk.config import ClerkConfig
    from photon_platform.clerk.server.app import create_app

    repo = _make_codex_repo(tmp_path)
    reg = get_default_registry()
    valid_groups = {"docs", "git", "code", "media", "system"}

    for spec in reg.list_all():
        d = spec.to_dict()
        assert d["group"] in valid_groups, f"Invalid group on {spec.id}: {d['group']}"
        assert d["scope"] in {"repo", "file", "workspace"}
        assert d["prominence"] in {"primary", "secondary", "palette_only"}

    # fs.trash must NOT appear on repo root (prevents accidental repo trashing), but MUST on files
    ctx_repo = determine_context(repo)
    repo_ids = {s.id for s in reg.list_for_context(ctx_repo, include_interactive=True)}
    assert "fs.trash" not in repo_ids

    ctx_file = determine_context(repo / "pyproject.toml")
    file_specs = {s.id: s for s in reg.list_for_context(ctx_file, include_interactive=True)}
    assert "fs.trash" in file_specs
    assert file_specs["fs.trash"].danger is True
    assert reg.get("publish.clean").danger is True

    # Make working tree dirty to verify health-aware recommendations in /api/actions
    (repo / "CHANGELOG.rst").write_text("dirty\n", encoding="utf-8")
    cfg = ClerkConfig(
        projects_dir=tmp_path / "PROJECTS",
        config_dir=tmp_path / "config",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        resp = client.get("/api/actions", params={"path": str(repo)}).json()
        assert resp["groups"]
        group_ids = {g["id"] for g in resp["groups"]}
        assert {"docs", "git", "code", "system"}.issubset(group_ids)
        assert "publish.build" in resp["recommended_ids"]
        assert "curate.rollup_check" in resp["recommended_ids"]
        log_action = next(a for a in resp["actions"] if a["id"] == "clerk.log")
        assert log_action["has_required_params"] is True
        assert log_action["mnemonic"] == "l"
