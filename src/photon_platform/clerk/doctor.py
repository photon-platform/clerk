"""Workspace, toolchain, Press manifest, agent symlink, and managed-service diagnostics."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

import click
import yaml
from rich.console import Console
from rich.table import Table

from .agents.registry import check_status as agents_check_status
from .census import discover_org_repos, discover_orgs, sweep_workspace
from .config import ClerkConfig, load_config, load_services
from .service import probe_service_health

__all__ = [
    "CONTEXT_MAX_BYTES",
    "EXPECTED_PYTHON_MINOR",
    "check_context_health",
    "check_press_manifest_alignment",
    "check_venv_health",
    "doctor_cmd",
    "run_doctor",
]

CONTEXT_MAX_BYTES = 20_000
EXPECTED_PYTHON_MINOR = "3.13"

_STRAY_ROOT_NAMES: frozenset[str] = frozenset(
    {
        ".ruff_cache",
        ".pytest_cache",
        ".mypy_cache",
        "explorer.log",
        "constructions",
    }
)

_EXPECTED_TOOLS: tuple[str, ...] = (
    "uv",
    "clerk",
    "clerk-mcp",
    "svxiv",
    "photon-app",
    "publish",
    "studio",
    "ruff",
    "pytest",
)


def check_press_manifest_alignment(projects_dir: Path) -> dict[str, Any]:
    """Compare ``geometor/press/resources/shelf.yaml`` against live ``geometor/`` directories."""
    shelf_path = projects_dir / "geometor" / "press" / "resources" / "shelf.yaml"
    geo_dir = projects_dir / "geometor"
    if not shelf_path.is_file() or not geo_dir.is_dir():
        return {"present": False, "catalog_count": 0, "missing_repos": [], "ok": True}

    try:
        raw = yaml.safe_load(shelf_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        return {"present": True, "ok": False, "error": str(exc)}

    catalog = raw.get("catalog", [])
    if not isinstance(catalog, list):
        catalog = []
    live_names = {p.name for p in discover_org_repos(geo_dir)}
    catalog_repos = [
        str(entry["repo"])
        for entry in catalog
        if isinstance(entry, dict) and entry.get("repo")
    ]
    missing_repos = sorted(
        r
        for r in catalog_repos
        if not ((projects_dir / r).is_dir() if "/" in r else r in live_names)
    )
    return {
        "present": True,
        "shelf_path": str(shelf_path),
        "catalog_count": len(catalog_repos),
        "missing_repos": missing_repos,
        "ok": len(missing_repos) == 0,
    }


def _read_ignored_orgs(projects_dir: Path) -> set[str]:
    """Return top-level directory names excluded by ``<projects_dir>/.geminiignore``."""
    ignore_file = projects_dir / ".geminiignore"
    ignored: set[str] = set()
    if not ignore_file.is_file():
        return ignored
    try:
        for raw_line in ignore_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            cleaned = line.rstrip("/")
            if "/" not in cleaned and "*" not in cleaned:
                ignored.add(cleaned)
    except OSError:
        return ignored
    return ignored


def check_context_health(
    projects_dir: Path,
    *,
    max_bytes: int = CONTEXT_MAX_BYTES,
) -> dict[str, Any]:
    """Audit workspace ``GEMINI.md`` hierarchy, symlinks, and root hygiene.

    Args:
        projects_dir: Workspace root (e.g. ``~/PROJECTS``).
        max_bytes: Soft byte ceiling for ``GEMINI.md`` files (Antigravity truncates at 24 KB).

    Returns:
        Structured dictionary describing context-file health and any hygiene findings.
    """
    if not projects_dir.is_dir():
        return {
            "ok": False,
            "max_bytes": max_bytes,
            "root_gemini_ok": False,
            "gemini_count": 0,
            "missing_org_gemini": [],
            "oversized_gemini": [],
            "broken_symlinks": [],
            "stray_root_artifacts": [],
        }

    ignored_orgs = _read_ignored_orgs(projects_dir)
    root_gemini = projects_dir / "GEMINI.md"
    root_gemini_ok = root_gemini.is_file()

    missing_org_gemini: list[str] = []
    oversized_gemini: list[dict[str, Any]] = []
    broken_symlinks: list[str] = []
    stray_root_artifacts: list[str] = []

    def _inspect_gemini(path: Path) -> bool:
        if path.is_symlink() and not path.exists():
            broken_symlinks.append(str(path.relative_to(projects_dir)))
            return False
        if not path.is_file():
            return False
        size = path.stat().st_size
        if size > max_bytes:
            oversized_gemini.append(
                {"path": str(path.relative_to(projects_dir)), "bytes": size}
            )
        return True

    gemini_count = 0
    if _inspect_gemini(root_gemini):
        gemini_count += 1

    # Check root entries for stray runtime artifacts and broken symlinks
    for entry in sorted(projects_dir.iterdir(), key=lambda p: p.name.lower()):
        name = entry.name
        if entry.is_symlink() and not entry.exists():
            rel = str(entry.relative_to(projects_dir))
            if rel not in broken_symlinks:
                broken_symlinks.append(rel)
            continue
        if name in _STRAY_ROOT_NAMES or (entry.is_file() and entry.suffix == ".log"):
            stray_root_artifacts.append(name)
            continue
        if entry.is_dir() and not name.startswith(".") and name != "todos":
            try:
                if not any(entry.iterdir()):
                    stray_root_artifacts.append(f"{name}/")
            except OSError:
                pass

    # Check org directories and depth-2 repo GEMINI.md files
    for org_dir in discover_orgs(projects_dir):
        if org_dir.name in ignored_orgs:
            continue
        for child in sorted(org_dir.iterdir(), key=lambda p: p.name.lower()):
            if child.is_symlink() and not child.exists():
                rel = str(child.relative_to(projects_dir))
                if rel not in broken_symlinks:
                    broken_symlinks.append(rel)

        org_gemini = org_dir / "GEMINI.md"
        if _inspect_gemini(org_gemini):
            gemini_count += 1
        elif discover_org_repos(org_dir):
            missing_org_gemini.append(org_dir.name)

        for repo_dir in discover_org_repos(org_dir):
            if _inspect_gemini(repo_dir / "GEMINI.md"):
                gemini_count += 1

    ok = (
        root_gemini_ok
        and not missing_org_gemini
        and not oversized_gemini
        and not broken_symlinks
        and not stray_root_artifacts
    )
    return {
        "ok": ok,
        "max_bytes": max_bytes,
        "root_gemini_ok": root_gemini_ok,
        "gemini_count": gemini_count,
        "missing_org_gemini": sorted(missing_org_gemini),
        "oversized_gemini": sorted(oversized_gemini, key=lambda x: x["path"]),
        "broken_symlinks": sorted(broken_symlinks),
        "stray_root_artifacts": sorted(stray_root_artifacts),
    }


def _detect_venv_python(venv_dir: Path) -> str | None:
    """Return ``major.minor`` Python version for a real virtual environment."""
    lib_dir = venv_dir / "lib"
    if lib_dir.is_dir():
        for entry in sorted(lib_dir.iterdir()):
            if entry.is_dir() and entry.name.startswith("python"):
                ver = entry.name.removeprefix("python")
                if ver:
                    return ver
    cfg = venv_dir / "pyvenv.cfg"
    if cfg.is_file():
        try:
            for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
                key, sep, val = line.partition("=")
                if sep and key.strip() in {"version_info", "version"}:
                    parts = val.strip().split(".")
                    if len(parts) >= 2:
                        return f"{parts[0]}.{parts[1]}"
        except OSError:
            pass
    return None


def _venv_has_distributions(venv_dir: Path) -> bool:
    """Return ``True`` if a real virtual environment contains installed packages."""
    lib_dir = venv_dir / "lib"
    if not lib_dir.is_dir():
        return False
    for sp in lib_dir.glob("python*/site-packages"):
        if sp.is_dir() and (any(sp.glob("*.dist-info")) or any(sp.glob("*.egg-info"))):
            return True
    return False


def _read_pinned_python(target_dir: Path) -> str | None:
    """Return ``major.minor`` if ``target_dir/.python-version`` explicitly pins one."""
    pin = target_dir / ".python-version"
    if not pin.is_file():
        return None
    try:
        lines = pin.read_text(encoding="utf-8").strip().splitlines()
        if not lines:
            return None
        parts = lines[0].strip().split(".")
    except OSError:
        return None
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        return f"{parts[0]}.{parts[1]}"
    return None


def check_venv_health(
    projects_dir: Path,
    *,
    expected_python: str = EXPECTED_PYTHON_MINOR,
) -> dict[str, Any]:
    """Audit Python/uv virtual environments across workspace orgs and repositories.

    Flags empty stub ``.venv`` directories (zero installed distributions),
    virtual environments targeting an unexpected Python minor version (unless
    explicitly pinned via ``.python-version``), legacy ``venv/`` directories,
    and broken ``.venv`` symlinks.

    Args:
        projects_dir: Workspace root (e.g. ``~/PROJECTS``).
        expected_python: Expected default Python ``major.minor`` version.

    Returns:
        Structured dictionary summarizing virtual-environment health.
    """
    if not projects_dir.is_dir():
        return {
            "ok": False,
            "expected_python": expected_python,
            "real_venv_count": 0,
            "symlink_count": 0,
            "stub_venvs": [],
            "wrong_python_venvs": [],
            "legacy_venvs": [],
            "broken_symlinks": [],
        }

    real_venv_count = 0
    symlink_count = 0
    stub_venvs: list[str] = []
    wrong_python_venvs: list[dict[str, str]] = []
    legacy_venvs: list[str] = []
    broken_symlinks: list[str] = []

    def _inspect_target(target_dir: Path) -> None:
        nonlocal real_venv_count, symlink_count
        venv_path = target_dir / ".venv"
        if venv_path.is_symlink():
            if not venv_path.exists():
                broken_symlinks.append(str(venv_path.relative_to(projects_dir)))
            else:
                symlink_count += 1
        elif venv_path.is_dir():
            real_venv_count += 1
            rel = str(venv_path.relative_to(projects_dir))
            if not _venv_has_distributions(venv_path):
                stub_venvs.append(rel)
            else:
                py_ver = _detect_venv_python(venv_path)
                target_py = _read_pinned_python(target_dir) or expected_python
                if py_ver and py_ver != target_py:
                    wrong_python_venvs.append(
                        {"path": rel, "python": py_ver, "expected": target_py}
                    )

        legacy_path = target_dir / "venv"
        if legacy_path.is_dir() and not legacy_path.is_symlink():
            legacy_venvs.append(str(legacy_path.relative_to(projects_dir)))

    for org_dir in discover_orgs(projects_dir):
        _inspect_target(org_dir)
        for repo_dir in discover_org_repos(org_dir):
            _inspect_target(repo_dir)

    ok = (
        not stub_venvs
        and not wrong_python_venvs
        and not legacy_venvs
        and not broken_symlinks
    )
    return {
        "ok": ok,
        "expected_python": expected_python,
        "real_venv_count": real_venv_count,
        "symlink_count": symlink_count,
        "stub_venvs": sorted(stub_venvs),
        "wrong_python_venvs": sorted(wrong_python_venvs, key=lambda x: x["path"]),
        "legacy_venvs": sorted(legacy_venvs),
        "broken_symlinks": sorted(broken_symlinks),
    }


def run_doctor(config: ClerkConfig | None = None) -> dict[str, Any]:
    """Run an end-to-end health audit of the PHOTON / GEOMETOR workspace and services.

    Args:
        config: Optional :class:`ClerkConfig` override.

    Returns:
        Structured JSON-serializable diagnostic report.
    """
    cfg = config or load_config()
    issues: list[str] = []

    # 1. Toolchain & global executables
    tools: dict[str, dict[str, Any]] = {}
    for tool in _EXPECTED_TOOLS:
        found = shutil.which(tool) or (
            str(Path.home() / ".local" / "bin" / tool)
            if (Path.home() / ".local" / "bin" / tool).is_file()
            else None
        )
        tools[tool] = {"ok": bool(found), "path": found}
        if not found:
            issues.append(f"Missing global tool: {tool}")

    # 2. Managed desktop-web services
    services_report: list[dict[str, Any]] = []
    for spec in load_services(cfg):
        health = probe_service_health(spec)
        services_report.append({**spec.to_dict(), "health": health})
        if not health["command_ok"]:
            issues.append(f"Service '{spec.id}' executable error: {health['command_error']}")

    # 3. Agent & skill symlink alignment
    agent_scope = (
        "all"
        if cfg.projects_dir == (Path.home() / "PROJECTS").resolve()
        else "workspaces"
    )
    agent_report = agents_check_status(projects_dir=cfg.projects_dir, scope=agent_scope)
    agent_entries = agent_report.checks
    agent_drifted = [
        e for e in agent_entries if e.status not in {"ok", "pending_source"}
    ]
    if agent_drifted:
        issues.append(f"{len(agent_drifted)} agent/skill symlink(s) out of sync")

    # 4. Workspace census rollup
    sweep = sweep_workspace(workspace_root=cfg.projects_dir, config=cfg)
    fleet = {
        "total_repos": sweep.total_repos,
        "dirty_count": sweep.dirty_count,
        "non_main_count": sweep.non_main_count,
        "ahead_count": sweep.ahead_count,
        "missing_docs_count": sweep.missing_docs_count,
        "stale_docs_count": sweep.stale_docs_count,
        "total_todos": sweep.total_todos,
        "elapsed_ms": round(sweep.elapsed_ms, 2),
    }

    # 5. Press shelf.yaml manifest alignment
    press_check = check_press_manifest_alignment(cfg.projects_dir)
    if not press_check.get("ok", True):
        issues.append(
            f"Press shelf.yaml drift: missing {press_check.get('missing_repos', [])}"
        )

    # 6. Context-file & workspace root hygiene
    context_check = check_context_health(cfg.projects_dir)
    if not context_check["root_gemini_ok"]:
        issues.append("Missing root GEMINI.md at workspace root")
    if context_check["missing_org_gemini"]:
        issues.append(
            f"Missing org GEMINI.md: {', '.join(context_check['missing_org_gemini'])}"
        )
    if context_check["oversized_gemini"]:
        names = ", ".join(
            f"{item['path']} ({item['bytes']} B)"
            for item in context_check["oversized_gemini"]
        )
        issues.append(f"Oversized GEMINI.md (>{context_check['max_bytes']} B): {names}")
    if context_check["broken_symlinks"]:
        issues.append(
            f"Broken context symlink(s): {', '.join(context_check['broken_symlinks'])}"
        )
    if context_check["stray_root_artifacts"]:
        issues.append(
            f"Stray workspace root artifact(s): {', '.join(context_check['stray_root_artifacts'])}"
        )

    # 7. Python / uv virtual-environment hygiene
    venv_check = check_venv_health(cfg.projects_dir)
    if venv_check["stub_venvs"]:
        issues.append(
            f"Empty stub .venv dir(s): {', '.join(venv_check['stub_venvs'])}"
        )
    if venv_check["wrong_python_venvs"]:
        formatted = ", ".join(
            f"{item['path']} ({item['python']} != {item['expected']})"
            for item in venv_check["wrong_python_venvs"]
        )
        issues.append(f"Non-{venv_check['expected_python']} .venv(s): {formatted}")
    if venv_check["legacy_venvs"]:
        issues.append(
            f"Legacy venv/ dir(s): {', '.join(venv_check['legacy_venvs'])}"
        )
    if venv_check["broken_symlinks"]:
        issues.append(
            f"Broken .venv symlink(s): {', '.join(venv_check['broken_symlinks'])}"
        )

    return {
        "ok": len(issues) == 0,
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "projects_dir": str(cfg.projects_dir),
        "issues": issues,
        "tools": tools,
        "services": services_report,
        "agents": {
            "total": len(agent_entries),
            "drifted": len(agent_drifted),
        },
        "fleet": fleet,
        "press": press_check,
        "context": context_check,
        "venvs": venv_check,
    }


@click.command("doctor")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON report.")
def doctor_cmd(as_json: bool) -> None:
    """Audit Python toolchain, managed web services, agents, Press manifest, and fleet health."""
    report = run_doctor()
    if as_json:
        click.echo(json.dumps(report, indent=2))
        return

    console = Console()
    console.print(
        f"[bold]PHOTON Clerk Doctor[/] — Python {report['python_version']} · {report['projects_dir']}"
    )

    svc_tbl = Table(title="Managed Desktop-Web Services")
    svc_tbl.add_column("ID", style="bold cyan")
    svc_tbl.add_column("URL")
    svc_tbl.add_column("Binary")
    svc_tbl.add_column("Installed")
    svc_tbl.add_column("Port")
    svc_tbl.add_column("Systemd")
    for s in report["services"]:
        h = s["health"]
        svc_tbl.add_row(
            s["id"],
            s["url"],
            "[green]ok[/]" if h["command_ok"] else f"[red]{h['command_error']}[/]",
            "yes" if h["installed"] else "no",
            "[green]open[/]" if h["port_open"] else "[dim]closed[/]",
            h["active_state"],
        )
    console.print(svc_tbl)

    f = report["fleet"]
    console.print(
        f"Fleet ({f['elapsed_ms']} ms): {f['total_repos']} repos · "
        f"{f['dirty_count']} dirty · {f['non_main_count']} non-main · "
        f"{f['ahead_count']} ahead · {f['missing_docs_count']} missing-docs · "
        f"{f['stale_docs_count']} stale-docs · {f['total_todos']} todos"
    )
    console.print(
        f"Agents: {report['agents']['total']} managed ({report['agents']['drifted']} drifted)"
    )
    if report["press"].get("present"):
        p = report["press"]
        press_state = "aligned" if p["ok"] else f"missing {p['missing_repos']}"
        console.print(f"Press shelf.yaml: {p['catalog_count']} cataloged · {press_state}")
    ctx = report.get("context") or {}
    if ctx:
        ctx_state = "ok" if ctx.get("ok") else "issues found"
        console.print(
            f"Context: {ctx.get('gemini_count', 0)} GEMINI.md · {ctx_state}"
        )
    venvs = report.get("venvs") or {}
    if venvs:
        venv_state = "ok" if venvs.get("ok") else "issues found"
        console.print(
            f"Venvs: {venvs.get('real_venv_count', 0)} real · "
            f"{venvs.get('symlink_count', 0)} symlinks · {venv_state}"
        )
    if report["issues"]:
        console.print("[bold yellow]Issues found:[/]")
        for issue in report["issues"]:
            console.print(f"  - {issue}")
    else:
        console.print("[bold green]All platform checks passed.[/]")
