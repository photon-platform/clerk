"""Tests for Phase 4: Interactive Git Workbench API and Ordered Todos CRUD."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient
from photon_platform.clerk.config import ClerkConfig
from photon_platform.clerk.server.app import create_app


def _init_git_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "clerk@test.local"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Clerk Test"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("# Demo\ninitial\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)


def _make_workspace(tmp_path: Path) -> tuple[ClerkConfig, Path]:
    ws = tmp_path / "PROJECTS"
    repo = ws / "photon-platform" / "demo-repo"
    _init_git_repo(repo)
    (repo / "docsrc" / "todos").mkdir(parents=True)
    (repo / "docsrc" / "todos" / "existing.rst").write_text(
        ":order: 5\n\nExisting Task\n=============\n\nDetails here.\n",
        encoding="utf-8",
    )
    cfg = ClerkConfig(
        projects_dir=ws,
        config_dir=tmp_path / "config",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    return cfg, repo


def test_git_workbench_stage_diff_commit_branch_stash_and_discard(tmp_path: Path) -> None:
    cfg, repo = _make_workspace(tmp_path)
    app = create_app(cfg)

    # Create a tracked modification + an untracked file
    (repo / "README.md").write_text("# Demo\ninitial\nupdated line\n", encoding="utf-8")
    (repo / "notes.txt").write_text("untracked note\n", encoding="utf-8")

    with TestClient(app) as client:
        wb = client.get("/api/git/workbench", params={"path": str(repo)}).json()
        assert wb["ok"] is True
        assert wb["branch"] == "main"
        assert wb["is_dirty"] is True
        assert wb["unstaged_count"] >= 1
        assert wb["untracked_count"] >= 1
        assert len(wb["commits"]) == 1

        # Working diff for modified tracked file
        d1 = client.get("/api/git/diff", params={"path": str(repo), "rel_path": "README.md"}).json()
        assert d1["ok"] is True
        assert "+updated line" in d1["diff"]

        # Synthetic diff preview for untracked file
        d2 = client.get("/api/git/diff", params={"path": str(repo), "rel_path": "notes.txt"}).json()
        assert d2["ok"] is True
        assert "+untracked note" in d2["diff"]

        # Stage README.md, verify staged diff, unstage, then stage again and commit
        st = client.post("/api/git/stage", json={"path": str(repo), "paths": ["README.md"]}).json()
        assert st["ok"] is True

        ds = client.get(
            "/api/git/diff",
            params={"path": str(repo), "rel_path": "README.md", "staged": "true"},
        ).json()
        assert ds["ok"] is True
        assert "+updated line" in ds["diff"]

        # Unstage README.md
        un = client.post("/api/git/unstage", json={"path": str(repo), "paths": ["README.md"]}).json()
        assert un["ok"] is True

        # Discard refuses untracked file
        bad_disc = client.post(
            "/api/git/discard",
            json={"path": str(repo), "rel_path": "notes.txt"},
        ).json()
        assert bad_disc["ok"] is False

        # Re-stage README.md and commit
        assert client.post("/api/git/stage", json={"path": str(repo), "paths": ["README.md"]}).json()["ok"] is True
        cm = client.post(
            "/api/git/commit",
            json={"path": str(repo), "message": "docs: update README"},
        ).json()
        assert cm["ok"] is True

        # Inspect new commit diff
        wb2 = client.get("/api/git/workbench", params={"path": str(repo)}).json()
        assert len(wb2["commits"]) == 2
        latest_hash = wb2["commits"][0]["hash"]
        cd = client.get("/api/git/diff", params={"path": str(repo), "commit": latest_hash}).json()
        assert cd["ok"] is True
        assert "+updated line" in cd["diff"]

        # Stash untracked + modified, then pop
        (repo / "README.md").write_text("# Demo\nstash me\n", encoding="utf-8")
        sp = client.post("/api/git/stash", json={"path": str(repo), "action": "push", "message": "wip"}).json()
        assert sp["ok"] is True
        assert client.get("/api/git/workbench", params={"path": str(repo)}).json()["stashes"]
        spop = client.post("/api/git/stash", json={"path": str(repo), "action": "pop"}).json()
        assert spop["ok"] is True

        # Discard tracked change cleanly
        disc = client.post("/api/git/discard", json={"path": str(repo), "rel_path": "README.md"}).json()
        assert disc["ok"] is True
        assert "stash me" not in (repo / "README.md").read_text(encoding="utf-8")

        # Create & switch branch
        br = client.post(
            "/api/git/checkout",
            json={"path": str(repo), "branch": "feature/workbench-test", "create": True},
        ).json()
        assert br["ok"] is True
        assert client.get("/api/git/workbench", params={"path": str(repo)}).json()["branch"] == "feature/workbench-test"


def test_todos_create_list_and_archive(tmp_path: Path) -> None:
    cfg, repo = _make_workspace(tmp_path)
    app = create_app(cfg)

    with TestClient(app) as client:
        t0 = client.get("/api/todos", params={"path": str(repo)}).json()
        assert t0["total"] == 1
        assert t0["items"][0]["summary"] == "Existing Task"

        # Create a new RST todo
        cr = client.post(
            "/api/todos/create",
            json={
                "path": str(repo),
                "title": "Build Split Workbench",
                "order": 2,
                "body": "Finish git and todos panes.",
                "ext": "rst",
            },
        ).json()
        assert cr["ok"] is True
        created_path = Path(cr["file_path"])
        assert created_path.is_file()
        assert ":order: 2" in created_path.read_text(encoding="utf-8")

        # List shows new todo sorted first by order
        t1 = client.get("/api/todos", params={"path": str(repo)}).json()
        assert t1["total"] == 2
        assert t1["items"][0]["summary"] == "Build Split Workbench"

        # Archive moves it into .archive/ so it no longer appears in active todos
        ar = client.post("/api/todos/archive", json={"file_path": str(created_path)}).json()
        assert ar["ok"] is True
        assert not created_path.exists()
        assert Path(ar["archived_to"]).is_file()

        t2 = client.get("/api/todos", params={"path": str(repo)}).json()
        assert t2["total"] == 1
