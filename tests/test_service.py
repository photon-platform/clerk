"""Tests for systemd --user service generation, .desktop launchers, and App Shell helpers."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

from photon_platform.clerk.clerk import cli
from photon_platform.clerk.config import ServiceSpec
from photon_platform.clerk.service import (
    install_service,
    render_desktop_entry,
    render_systemd_unit,
    uninstall_service,
)
from photon_platform.clerk.shell import build_clerk_url, ensure_desktop_launcher, parse_shell_args


def _sample_spec(tmp_path: Path) -> ServiceSpec:
    return ServiceSpec(
        id="clerkd",
        title="PHOTON Clerk",
        command=("/home/phi/.local/bin/clerk", "serve", "--host", "127.0.0.1", "--port", "7777"),
        host="127.0.0.1",
        port=7777,
        working_dir=tmp_path,
        app_id="org.photon.Clerk",
    )


def test_render_systemd_unit_and_desktop_entry(tmp_path: Path) -> None:
    spec = _sample_spec(tmp_path)
    unit = render_systemd_unit(spec)
    assert "[Unit]" in unit
    assert "[Service]" in unit
    assert "ExecStart=/home/phi/.local/bin/clerk serve --host 127.0.0.1 --port 7777" in unit
    assert f"WorkingDirectory={tmp_path}" in unit
    assert "Restart=on-failure" in unit
    assert "WantedBy=default.target" in unit

    desktop = render_desktop_entry(spec, launcher_bin="/usr/local/bin/photon-app")
    assert "[Desktop Entry]" in desktop
    assert "Name=PHOTON Clerk" in desktop
    assert "StartupWMClass=org.photon.Clerk" in desktop
    assert "--wm-class org.photon.Clerk" in desktop
    assert "--url http://127.0.0.1:7777" in desktop
    assert "--service clerkd" in desktop
    assert "Terminal=false" in desktop


def test_install_and_uninstall_service_isolated(tmp_path: Path) -> None:
    spec = _sample_spec(tmp_path)
    s_dir = tmp_path / "systemd"
    a_dir = tmp_path / "applications"

    dry = install_service(spec, systemd_dir=s_dir, applications_dir=a_dir, dry_run=True)
    assert dry["ok"] is True
    assert dry["dry_run"] is True
    assert not (s_dir / "clerkd.service").exists()

    real = install_service(
        spec,
        systemd_dir=s_dir,
        applications_dir=a_dir,
        enable=False,
        start=False,
        dry_run=False,
    )
    assert real["ok"] is True
    assert (s_dir / "clerkd.service").is_file()
    assert (a_dir / "org.photon.Clerk.desktop").is_file()

    with patch("photon_platform.clerk.service._run_systemctl", return_value=(0, "", "")):
        uninstalled = uninstall_service("clerkd", systemd_dir=s_dir, applications_dir=a_dir)
    assert uninstalled["ok"] is True
    assert not (s_dir / "clerkd.service").exists()
    assert not (a_dir / "org.photon.Clerk.desktop").exists()


def test_ensure_desktop_launcher_creates_canonical_entry(tmp_path: Path) -> None:
    apps_dir = tmp_path / "applications"
    icon = tmp_path / "logo.png"
    icon.write_bytes(b"fake")
    created = ensure_desktop_launcher(
        app_id="org.photon.Clerk",
        title="PHOTON Clerk",
        url="http://127.0.0.1:7777/#path=/tmp",
        wm_class="org.photon.Clerk",
        icon_path=str(icon),
        service_id="clerkd",
        applications_dir=apps_dir,
    )
    assert created == apps_dir / "org.photon.Clerk.desktop"
    text = created.read_text(encoding="utf-8")
    assert f"Icon={icon}" in text
    assert "StartupWMClass=org.photon.Clerk" in text
    assert "#path=" not in text


def test_cli_service_install_dry_run_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["service", "install", "clerkd", "--dry-run", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["dry_run"] is True
    assert data["id"] == "clerkd"
    assert "[Service]" in data["unit_text"]
    assert "[Desktop Entry]" in data["desktop_text"]


def test_shell_url_builder_and_arg_parser(tmp_path: Path) -> None:
    url_path = build_clerk_url("http://127.0.0.1:7777/", path=tmp_path)
    assert url_path.startswith("http://127.0.0.1:7777/#path=")
    url_slot = build_clerk_url("http://127.0.0.1:7777", slot="ai-review")
    assert url_slot == "http://127.0.0.1:7777/#focus=ai-review"
    assert build_clerk_url("http://127.0.0.1:7777") == "http://127.0.0.1:7777/"

    ns = parse_shell_args(
        ["--url", "http://127.0.0.1:8080", "--id", "org.photon.Test", "--new", "--service", "test"]
    )
    assert ns.url == "http://127.0.0.1:8080"
    assert ns.app_id == "org.photon.Test"
    assert ns.new is True
    assert ns.service == "test"
