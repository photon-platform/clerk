"""Tests for systemd --user service generation, .desktop launchers, and App Shell helpers."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner
from photon_platform.clerk.clerk import cli
from photon_platform.clerk.config import ClerkConfig, ServiceSpec, load_services
from photon_platform.clerk.doctor import (
    check_context_health,
    check_press_manifest_alignment,
    check_venv_health,
    run_doctor,
)
from photon_platform.clerk.service import (
    install_all_services,
    install_service,
    probe_service_health,
    render_desktop_entry,
    render_services_toml,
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


def test_ecosystem_service_discovery_install_all_and_toml(tmp_path: Path) -> None:
    ws = tmp_path / "PROJECTS"
    (ws / "phi-WORKS" / "manager").mkdir(parents=True)
    (ws / "illumiphi" / "dots-and-prayers").mkdir(parents=True)
    (ws / "phi-WORKS" / "propagate").mkdir(parents=True)
    (ws / "geometor" / "explorer").mkdir(parents=True)
    (ws / "geometor" / "press").mkdir(parents=True)
    (ws / "harmonic-resonance" / "chordulator").mkdir(parents=True)

    cfg = ClerkConfig(
        projects_dir=ws,
        config_dir=tmp_path / "config",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    specs = load_services(cfg)
    ids = [s.id for s in specs]
    assert ids == [
        "clerkd",
        "phi-works-manager",
        "dots-and-prayers",
        "phi-works-propagate",
        "geometor-explorer",
        "chordulator-studio",
        "geometor-press",
    ]
    assert len({s.port for s in specs}) == 7

    toml_txt = render_services_toml(specs)
    assert '[services."phi-works-manager"]' in toml_txt
    assert '[services."dots-and-prayers"]' in toml_txt
    assert '[services."chordulator-studio"]' in toml_txt
    assert '[services."geometor-press"]' in toml_txt

    s_dir = tmp_path / "systemd"
    a_dir = tmp_path / "apps"
    installed = install_all_services(
        config=cfg,
        systemd_dir=s_dir,
        applications_dir=a_dir,
        enable=False,
        start=False,
    )
    assert len(installed) == 7
    assert (s_dir / "phi-works-manager.service").is_file()
    assert (s_dir / "chordulator-studio.service").is_file()
    assert (s_dir / "geometor-press.service").is_file()
    assert (a_dir / "org.photon.PhiWorksManager.desktop").is_file()
    assert (a_dir / "org.photon.DotsAndPrayers.desktop").is_file()
    assert (a_dir / "org.photon.GeometorExplorer.desktop").is_file()
    assert (a_dir / "org.photon.ChordulatorStudio.desktop").is_file()
    assert (a_dir / "org.photon.GeometorPress.desktop").is_file()


def test_probe_service_health_detects_broken_shebang_and_doctor(tmp_path: Path) -> None:
    bad_script = tmp_path / "bad_flask"
    bad_script.write_text("#!/nonexistent/pyenv/python3\nprint('hi')\n", encoding="utf-8")
    spec = ServiceSpec(
        id="broken-app",
        title="Broken App",
        command=(str(bad_script), "run"),
        port=59999,
        working_dir=tmp_path,
    )
    health = probe_service_health(spec, systemd_dir=tmp_path)
    assert health["command_ok"] is False
    assert "broken shebang" in (health["command_error"] or "")

    ws = tmp_path / "PROJECTS"
    (ws / "geometor" / "euclid" / ".git").mkdir(parents=True)
    (ws / "phiarchitect" / "GOR-9").mkdir(parents=True)
    shelf = ws / "geometor" / "press" / "resources" / "shelf.yaml"
    shelf.parent.mkdir(parents=True)
    shelf.write_text(
        "catalog:\n  - repo: euclid\n  - repo: phiarchitect/GOR-9\n  - repo: missing_codex\n",
        encoding="utf-8",
    )
    press = check_press_manifest_alignment(ws)
    assert press["present"] is True
    assert press["ok"] is False
    assert press["missing_repos"] == ["missing_codex"]

    cfg = ClerkConfig(
        projects_dir=ws,
        config_dir=tmp_path / "cfg",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    report = run_doctor(cfg)
    assert "fleet" in report
    assert "services" in report
    assert "context" in report
    assert "venvs" in report
    assert report["press"]["missing_repos"] == ["missing_codex"]


def test_check_context_health_detects_missing_oversized_broken_and_stray(tmp_path: Path) -> None:
    ws = tmp_path / "PROJECTS"
    (ws / "geometor" / "euclid" / ".git").mkdir(parents=True)
    (ws / "photon-platform" / "clerk" / ".git").mkdir(parents=True)
    (ws / "illumiphi" / "client" / ".git").mkdir(parents=True)
    (ws / ".geminiignore").write_text("illumiphi/\n", encoding="utf-8")

    # Root GEMINI.md ok, geometor GEMINI.md ok, photon-platform missing GEMINI.md
    (ws / "GEMINI.md").write_text("# PROJECTS\n", encoding="utf-8")
    (ws / "geometor" / "GEMINI.md").write_text("# GEOMETOR\n", encoding="utf-8")
    # Oversized repo GEMINI.md
    (ws / "geometor" / "euclid" / "GEMINI.md").write_text("x" * 25_000, encoding="utf-8")
    # Broken symlink in org root
    (ws / "geometor" / "STANDARDS.md").symlink_to(".config/NONEXISTENT.md")
    # Stray runtime artifacts at workspace root
    (ws / "explorer.log").write_text("log\n", encoding="utf-8")
    (ws / "constructions").mkdir()

    res = check_context_health(ws, max_bytes=20_000)
    assert res["ok"] is False
    assert res["root_gemini_ok"] is True
    assert res["missing_org_gemini"] == ["photon-platform"]
    assert len(res["oversized_gemini"]) == 1
    assert res["oversized_gemini"][0]["path"] == "geometor/euclid/GEMINI.md"
    assert res["broken_symlinks"] == ["geometor/STANDARDS.md"]
    assert "explorer.log" in res["stray_root_artifacts"]
    assert "constructions" in res["stray_root_artifacts"]

    # Clean up issues and confirm green pass
    (ws / "photon-platform" / "GEMINI.md").write_text("# PHOTON\n", encoding="utf-8")
    (ws / "geometor" / "euclid" / "GEMINI.md").write_text("# Euclid\n", encoding="utf-8")
    (ws / "geometor" / "STANDARDS.md").unlink()
    (ws / "explorer.log").unlink()
    (ws / "constructions").rmdir()

    res_clean = check_context_health(ws, max_bytes=20_000)
    assert res_clean["ok"] is True
    assert res_clean["gemini_count"] == 4


def test_check_venv_health_detects_stubs_wrong_python_legacy_and_broken(
    tmp_path: Path,
) -> None:
    ws = tmp_path / "PROJECTS"
    geo = ws / "geometor"
    # Shared org 3.13 venv with an installed package
    (geo / ".venv" / "lib" / "python3.13" / "site-packages" / "sympy-1.13.dist-info").mkdir(
        parents=True
    )

    # Valid symlinked codex repo
    (geo / "euclid" / ".git").mkdir(parents=True)
    (geo / "euclid" / ".venv").symlink_to("../.venv")

    # Empty 0-dist stub .venv
    (geo / "stubrepo" / ".git").mkdir(parents=True)
    (geo / "stubrepo" / ".venv" / "lib" / "python3.13" / "site-packages").mkdir(parents=True)

    # Non-3.13 venv without .python-version pin
    (geo / "oldpy" / ".git").mkdir(parents=True)
    (geo / "oldpy" / ".venv" / "lib" / "python3.12" / "site-packages" / "pkg-0.1.dist-info").mkdir(
        parents=True
    )

    # Explicitly pinned 3.11 venv + compatibility symlink venv -> .venv (should be OK)
    pw = ws / "phi-WORKS"
    (pw / "cad" / ".git").mkdir(parents=True)
    (pw / "cad" / ".python-version").write_text("3.11\n", encoding="utf-8")
    (pw / "cad" / ".venv" / "lib" / "python3.11" / "site-packages" / "occ-0.1.dist-info").mkdir(
        parents=True
    )
    (pw / "cad" / "venv").symlink_to(".venv")

    # Real legacy venv/ dir + broken .venv symlink
    (pw / "legacy" / ".git").mkdir(parents=True)
    (pw / "legacy" / "venv").mkdir(parents=True)
    (pw / "legacy" / ".venv").symlink_to("../nonexistent")

    res = check_venv_health(ws, expected_python="3.13")
    assert res["ok"] is False
    assert res["symlink_count"] == 1
    assert res["real_venv_count"] == 4
    assert res["stub_venvs"] == ["geometor/stubrepo/.venv"]
    assert res["wrong_python_venvs"] == [
        {"path": "geometor/oldpy/.venv", "python": "3.12", "expected": "3.13"}
    ]
    assert res["legacy_venvs"] == ["phi-WORKS/legacy/venv"]
    assert res["broken_symlinks"] == ["phi-WORKS/legacy/.venv"]



