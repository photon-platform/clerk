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
from .census import discover_org_repos, sweep_workspace
from .config import ClerkConfig, load_config, load_services
from .service import probe_service_health

__all__ = [
    "check_press_manifest_alignment",
    "doctor_cmd",
    "run_doctor",
]

_EXPECTED_TOOLS: tuple[str, ...] = (
    "uv",
    "clerk",
    "clerk-mcp",
    "svxiv",
    "photon-app",
    "publish",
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
    if report["issues"]:
        console.print("[bold yellow]Issues found:[/]")
        for issue in report["issues"]:
            console.print(f"  - {issue}")
    else:
        console.print("[bold green]All platform checks passed.[/]")
