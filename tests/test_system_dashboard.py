"""Unit and FastAPI integration tests for Home, Root, and Filesystem Dashboards."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from photon_platform.clerk.config import ClerkConfig
from photon_platform.clerk.server.app import create_app
from photon_platform.clerk.system import (
    build_system_dashboard,
    get_disk_mounts,
    get_host_vitals,
    scan_directory_sizes,
)


def test_host_vitals_and_mounts() -> None:
    vitals = get_host_vitals()
    assert vitals["hostname"]
    assert vitals["cpu_count"] >= 1
    assert vitals["memory"]["total_bytes"] >= 0
    assert isinstance(vitals["reboot_required"], bool)

    mounts = get_disk_mounts()
    assert len(mounts) >= 1
    assert all(m["total_bytes"] > 0 for m in mounts)
    assert all(m["severity"] in {"ok", "warn", "danger"} for m in mounts)


def test_scan_directory_sizes_and_hidden_toggle(tmp_path: Path) -> None:
    big_dir = tmp_path / "big_folder"
    big_dir.mkdir()
    (big_dir / "payload.bin").write_bytes(b"x" * 65536)

    hidden_dir = tmp_path / ".cache_blob"
    hidden_dir.mkdir()
    (hidden_dir / "blob.bin").write_bytes(b"y" * 32768)

    (tmp_path / "small.txt").write_text("hello", encoding="utf-8")

    with_hidden = scan_directory_sizes(tmp_path, include_hidden=True, refresh=True)
    assert with_hidden["cached"] is False
    names = [item["name"] for item in with_hidden["items"]]
    assert "big_folder" in names
    assert ".cache_blob" in names
    assert with_hidden["items"][0]["name"] == "big_folder"
    assert sum(item["share_pct"] for item in with_hidden["items"]) > 0

    # Cached hit on second call
    cached = scan_directory_sizes(tmp_path, include_hidden=True, refresh=False)
    assert cached["cached"] is True

    # Excluding hidden filters out dotfiles/dotdirs
    no_hidden = scan_directory_sizes(tmp_path, include_hidden=False, refresh=True)
    no_hidden_names = [item["name"] for item in no_hidden["items"]]
    assert ".cache_blob" not in no_hidden_names
    assert "big_folder" in no_hidden_names


def test_system_dashboard_scopes_and_api_routes(tmp_path: Path) -> None:
    cfg = ClerkConfig(
        projects_dir=tmp_path / "PROJECTS",
        config_dir=tmp_path / "cfg",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    cfg.projects_dir.mkdir(parents=True)

    root_dash = build_system_dashboard(Path("/"), config=cfg)
    assert root_dash["scope"] == "root"
    assert root_dash["disk"]["total_bytes"] > 0
    assert "updates" in root_dash

    home_dash = build_system_dashboard(Path.home(), config=cfg)
    assert home_dash["scope"] == "home"
    assert "home" in home_dash
    assert "trash" in home_dash["home"]

    fs_dash = build_system_dashboard(tmp_path, config=cfg)
    assert fs_dash["scope"] == "filesystem"

    app = create_app(cfg)
    with TestClient(app) as client:
        resp_root = client.get("/api/system/dashboard", params={"path": "/"})
        assert resp_root.status_code == 200
        assert resp_root.json()["scope"] == "root"

        resp_home = client.get("/api/system/dashboard", params={"path": str(Path.home())})
        assert resp_home.status_code == 200
        assert resp_home.json()["scope"] == "home"

        resp_sizes = client.get(
            "/api/system/sizes",
            params={"path": str(tmp_path), "include_hidden": "true", "refresh": "true"},
        )
        assert resp_sizes.status_code == 200
        assert resp_sizes.json()["path"] == str(tmp_path.resolve())
