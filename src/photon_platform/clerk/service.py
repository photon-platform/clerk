"""Declarative ``systemd --user`` and XDG ``.desktop`` service manager for PHOTON web apps."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Any

import click
from rich.console import Console
from rich.table import Table

from .config import ClerkConfig, ServiceSpec, load_config, load_services

__all__ = [
    "control_service",
    "default_applications_dir",
    "default_systemd_user_dir",
    "install_all_services",
    "install_service",
    "launch_service_window",
    "probe_service_health",
    "render_desktop_entry",
    "render_services_toml",
    "render_systemd_unit",
    "service_cmd",
    "service_logs",
    "service_status",
    "uninstall_service",
]


def default_systemd_user_dir() -> Path:
    """Return ``~/.config/systemd/user`` (honoring ``XDG_CONFIG_HOME``)."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "systemd" / "user"


def default_applications_dir() -> Path:
    """Return ``~/.local/share/applications`` (honoring ``XDG_DATA_HOME``)."""
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
    return base / "applications"


def _default_icon_for_service(spec: ServiceSpec) -> str:
    if spec.icon:
        return spec.icon
    bundled = Path(__file__).resolve().parent / "web" / "logo.png"
    if bundled.is_file():
        return str(bundled)
    medallion = (
        Path.home()
        / "PROJECTS"
        / "photon-platform"
        / "clerk"
        / "docsrc"
        / "_static"
        / "logo.png"
    )
    if medallion.is_file():
        return str(medallion)
    return "utilities-terminal"


def _refresh_desktop_database(applications_dir: Path) -> None:
    """Ask XDG desktop database to re-index launchers so GNOME Alt-Tab updates immediately."""
    updater = shutil.which("update-desktop-database")
    if updater is None:
        return
    subprocess.run(
        [updater, str(applications_dir)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def render_systemd_unit(spec: ServiceSpec) -> str:
    """Render an unprivileged ``systemd --user`` unit file for ``spec``.

    Args:
        spec: Declarative :class:`ServiceSpec`.

    Returns:
        Formatted INI unit file text.
    """
    exec_start = shlex.join(spec.command)
    work_dir = str(spec.working_dir or Path.home() / "PROJECTS")
    local_bin = str(Path.home() / ".local" / "bin")
    lines = [
        "[Unit]",
        f"Description={spec.title} ({spec.url})",
        "After=default.target",
        "",
        "[Service]",
        "Type=simple",
        f"ExecStart={exec_start}",
        f"WorkingDirectory={work_dir}",
        "Restart=on-failure",
        "RestartSec=2",
        "TimeoutStopSec=5",
        "Environment=PYTHONUNBUFFERED=1",
        f"Environment=PATH={local_bin}:/usr/local/bin:/usr/bin:/bin",
        "",
        "[Install]",
        "WantedBy=default.target",
        "",
    ]
    return "\n".join(lines)


def render_desktop_entry(
    spec: ServiceSpec,
    *,
    launcher_bin: str | None = None,
) -> str:
    """Render an XDG ``.desktop`` file for Pop!_OS Super launcher and Alt-Tab identity.

    Args:
        spec: Declarative :class:`ServiceSpec`.
        launcher_bin: Explicit path to ``photon-app`` (defaults to ``~/.local/bin/photon-app``).

    Returns:
        Formatted ``.desktop`` file text.
    """
    app_bin = launcher_bin or shutil.which("photon-app") or str(
        Path.home() / ".local" / "bin" / "photon-app"
    )
    app_id = spec.app_id or f"org.photon.{spec.id}"
    wm_class = app_id
    icon = _default_icon_for_service(spec)
    exec_cmd = shlex.join(
        [
            app_bin,
            "--id",
            app_id,
            "--wm-class",
            wm_class,
            "--title",
            spec.title,
            "--url",
            spec.url,
            "--service",
            spec.id,
            "--icon",
            icon,
        ]
    )
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.0",
        f"Name={spec.title}",
        f"Comment=PHOTON Desktop-Web App ({spec.url})",
        f"Exec={exec_cmd}",
        f"Icon={icon}",
        "Terminal=false",
        "Categories=Development;Utility;",
        f"StartupWMClass={wm_class}",
        "StartupNotify=true",
        "",
    ]
    return "\n".join(lines)


def _run_systemctl(args: list[str]) -> tuple[int, str, str]:
    if shutil.which("systemctl") is None:
        return 127, "", "systemctl not found on PATH"
    proc = subprocess.run(
        ["systemctl", "--user", *args],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def service_status(
    service_id: str,
    *,
    systemd_dir: Path | None = None,
) -> dict[str, Any]:
    """Inspect installation and live ``systemd --user`` status for ``service_id``."""
    unit_name = f"{service_id}.service"
    unit_path = (systemd_dir or default_systemd_user_dir()) / unit_name
    installed = unit_path.is_file()

    rc, out, err = _run_systemctl(
        [
            "show",
            unit_name,
            "--property=ActiveState,SubState,MainPID,UnitFileState,LoadState",
        ]
    )
    props: dict[str, str] = {}
    if rc == 0:
        for line in out.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                props[k.strip()] = v.strip()

    return {
        "id": service_id,
        "unit": unit_name,
        "unit_path": str(unit_path),
        "installed": installed,
        "active_state": props.get("ActiveState", "unknown" if rc != 0 else "inactive"),
        "sub_state": props.get("SubState", ""),
        "enabled_state": props.get("UnitFileState", ""),
        "pid": int(props["MainPID"]) if props.get("MainPID", "").isdigit() else 0,
        "systemctl_ok": rc == 0,
        "systemctl_error": err if rc != 0 else None,
    }


def install_service(
    spec: ServiceSpec,
    *,
    systemd_dir: Path | None = None,
    applications_dir: Path | None = None,
    enable: bool = True,
    start: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Write ``.service`` and ``.desktop`` files for ``spec`` and optionally enable/start it."""
    s_dir = systemd_dir or default_systemd_user_dir()
    a_dir = applications_dir or default_applications_dir()
    app_id = spec.app_id or f"org.photon.{spec.id}"
    unit_path = s_dir / f"{spec.id}.service"
    desktop_path = a_dir / f"{app_id}.desktop"
    legacy_desktop = a_dir / f"photon-{spec.id}.desktop"

    unit_text = render_systemd_unit(spec)
    desktop_text = render_desktop_entry(spec)

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "id": spec.id,
            "unit_path": str(unit_path),
            "desktop_path": str(desktop_path),
            "unit_text": unit_text,
            "desktop_text": desktop_text,
        }

    s_dir.mkdir(parents=True, exist_ok=True)
    a_dir.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(unit_text, encoding="utf-8")
    desktop_path.write_text(desktop_text, encoding="utf-8")
    if legacy_desktop != desktop_path and legacy_desktop.exists():
        legacy_desktop.unlink()
    _refresh_desktop_database(a_dir)

    actions: list[dict[str, Any]] = []
    if enable or start:
        rc, out, err = _run_systemctl(["daemon-reload"])
        actions.append({"cmd": "daemon-reload", "rc": rc, "out": out, "err": err})
        if enable and start:
            rc2, out2, err2 = _run_systemctl(["enable", "--now", f"{spec.id}.service"])
            actions.append({"cmd": "enable --now", "rc": rc2, "out": out2, "err": err2})
        elif enable:
            rc2, out2, err2 = _run_systemctl(["enable", f"{spec.id}.service"])
            actions.append({"cmd": "enable", "rc": rc2, "out": out2, "err": err2})
        elif start:
            rc2, out2, err2 = _run_systemctl(["start", f"{spec.id}.service"])
            actions.append({"cmd": "start", "rc": rc2, "out": out2, "err": err2})

    all_ok = all(a["rc"] == 0 for a in actions) if actions else True
    return {
        "ok": all_ok,
        "dry_run": False,
        "id": spec.id,
        "unit_path": str(unit_path),
        "desktop_path": str(desktop_path),
        "systemctl_actions": actions,
    }


def uninstall_service(
    service_id: str,
    *,
    systemd_dir: Path | None = None,
    applications_dir: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Disable, stop, and remove the ``.service`` and ``.desktop`` files for ``service_id``."""
    s_dir = systemd_dir or default_systemd_user_dir()
    a_dir = applications_dir or default_applications_dir()
    unit_path = s_dir / f"{service_id}.service"
    spec = _find_spec(service_id)
    app_id = (spec.app_id if spec and spec.app_id else f"org.photon.{service_id}")
    desktop_candidates = [a_dir / f"{app_id}.desktop", a_dir / f"photon-{service_id}.desktop"]

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "id": service_id,
            "would_remove": [
                str(p) for p in [unit_path, *dict.fromkeys(desktop_candidates)] if p.exists()
            ],
        }

    _run_systemctl(["disable", "--now", f"{service_id}.service"])
    removed: list[str] = []
    for p in [unit_path, *dict.fromkeys(desktop_candidates)]:
        if p.exists():
            p.unlink()
            removed.append(str(p))
    _refresh_desktop_database(a_dir)
    _run_systemctl(["daemon-reload"])
    return {"ok": True, "dry_run": False, "id": service_id, "removed": removed}


def control_service(service_id: str, verb: str) -> dict[str, Any]:
    """Run ``systemctl --user <verb> <service_id>.service``."""
    allowed = {"start", "stop", "restart", "enable", "disable"}
    if verb not in allowed:
        return {"ok": False, "error": f"Unsupported service verb: {verb}"}
    rc, out, err = _run_systemctl([verb, f"{service_id}.service"])
    return {
        "ok": rc == 0,
        "id": service_id,
        "verb": verb,
        "returncode": rc,
        "stdout": out,
        "stderr": err,
    }


def service_logs(service_id: str, *, lines: int = 80) -> dict[str, Any]:
    """Fetch recent ``journalctl --user`` logs for ``service_id``."""
    if shutil.which("journalctl") is None:
        return {"ok": False, "id": service_id, "error": "journalctl not found on PATH", "logs": ""}
    proc = subprocess.run(
        ["journalctl", "--user", "-u", f"{service_id}.service", "-n", str(lines), "--no-pager"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return {
        "ok": proc.returncode == 0,
        "id": service_id,
        "logs": proc.stdout,
        "stderr": proc.stderr.strip(),
    }


def _check_executable(cmd0: str) -> tuple[bool, str | None]:
    """Verify ``cmd0`` exists and (if a script) has a valid shebang interpreter."""
    p = Path(cmd0)
    resolved: Path | None = None
    if p.is_absolute():
        if not p.exists():
            return False, f"executable missing: {cmd0}"
        resolved = p
    else:
        found = shutil.which(cmd0)
        if not found:
            return False, f"executable not on PATH: {cmd0}"
        resolved = Path(found)

    try:
        with resolved.open("rb") as handle:
            first_line = handle.readline(256)
        if first_line.startswith(b"#!"):
            shebang = first_line[2:].decode("utf-8", errors="ignore").strip()
            interp = shebang.split()[0] if shebang else ""
            if interp and interp != "/usr/bin/env" and not Path(interp).exists():
                return False, f"broken shebang interpreter: {interp}"
    except OSError as exc:
        return False, str(exc)
    return True, None


def _is_tcp_open(host: str, port: int, timeout: float = 0.15) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def probe_service_health(
    spec: ServiceSpec,
    *,
    systemd_dir: Path | None = None,
) -> dict[str, Any]:
    """Combine systemd status, live TCP port reachability, and command interpreter check."""
    st = service_status(spec.id, systemd_dir=systemd_dir)
    cmd_ok, cmd_err = _check_executable(spec.command[0]) if spec.command else (False, "empty command")
    port_open = _is_tcp_open(spec.host, spec.port)
    icon_resolved = _default_icon_for_service(spec)
    return {
        **st,
        "port_open": port_open,
        "command_ok": cmd_ok,
        "command_error": cmd_err,
        "icon_resolved": icon_resolved,
    }


def install_all_services(
    *,
    config: ClerkConfig | None = None,
    systemd_dir: Path | None = None,
    applications_dir: Path | None = None,
    enable: bool = True,
    start: bool = True,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    """Install systemd units and ``.desktop`` launchers for every discovered PHOTON service."""
    results: list[dict[str, Any]] = []
    for spec in load_services(config):
        results.append(
            install_service(
                spec,
                systemd_dir=systemd_dir,
                applications_dir=applications_dir,
                enable=enable,
                start=start,
                dry_run=dry_run,
            )
        )
    return results


def launch_service_window(
    spec: ServiceSpec,
    *,
    new_window: bool = False,
    detach: bool = True,
    launcher_bin: str | None = None,
) -> dict[str, Any]:
    """Launch or raise ``spec`` inside a standalone GTK3/WebKit2GTK ``photon-app`` window."""
    app_bin = launcher_bin or shutil.which("photon-app") or str(
        Path.home() / ".local" / "bin" / "photon-app"
    )
    app_id = spec.app_id or f"org.photon.{spec.id}"
    icon = _default_icon_for_service(spec)
    cmd = [
        app_bin,
        "--id",
        app_id,
        "--wm-class",
        app_id,
        "--title",
        spec.title,
        "--url",
        spec.url,
        "--service",
        spec.id,
        "--icon",
        icon,
    ]
    if new_window:
        cmd.append("--new")
    if detach:
        subprocess.Popen(
            cmd,
            cwd=spec.working_dir if spec.working_dir and spec.working_dir.is_dir() else None,
            start_new_session=True,
        )
        return {"ok": True, "id": spec.id, "url": spec.url, "command": cmd}
    proc = subprocess.run(cmd, check=False)
    return {"ok": proc.returncode == 0, "id": spec.id, "returncode": proc.returncode, "command": cmd}


def render_services_toml(specs: list[ServiceSpec]) -> str:
    """Serialize service specifications to a clean documented ``services.toml`` file."""
    lines = [
        "# PHOTON Clerk Managed Desktop-Web Services (~/.config/clerk/services.toml)",
        "# Manage via: clerk service list | install --all | open <id> | restart <id>",
        "",
    ]
    for spec in specs:
        lines.append(f'[services."{spec.id}"]')
        lines.append(f"title = {json.dumps(spec.title)}")
        lines.append(f"host = {json.dumps(spec.host)}")
        lines.append(f"port = {spec.port}")
        if spec.working_dir:
            lines.append(f"working_dir = {json.dumps(str(spec.working_dir))}")
        if spec.icon:
            lines.append(f"icon = {json.dumps(spec.icon)}")
        if spec.app_id:
            lines.append(f"app_id = {json.dumps(spec.app_id)}")
        lines.append(f"auto_start = {'true' if spec.auto_start else 'false'}")
        lines.append(f"command = {json.dumps(list(spec.command))}")
        lines.append("")
    return "\n".join(lines)


def _find_spec(service_id: str, cfg: ClerkConfig | None = None) -> ServiceSpec | None:
    for spec in load_services(cfg):
        if spec.id == service_id:
            return spec
    return None


@click.group("service")
def service_cmd() -> None:
    """Manage persistent ``systemd --user`` background services and ``.desktop`` launchers."""


@service_cmd.command("list")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def service_list_cmd(as_json: bool) -> None:
    """List all configured PHOTON services and their live systemd & port states."""
    specs = load_services()
    rows = [{**spec.to_dict(), "status": probe_service_health(spec)} for spec in specs]
    if as_json:
        click.echo(json.dumps({"services": rows}, indent=2))
        return
    tbl = Table(title="PHOTON Managed Services")
    tbl.add_column("ID", style="bold cyan")
    tbl.add_column("Title")
    tbl.add_column("URL")
    tbl.add_column("Installed")
    tbl.add_column("Port")
    tbl.add_column("Binary")
    tbl.add_column("State")
    for row in rows:
        st = row["status"]
        state = st["active_state"]
        color = "green" if (state == "active" or st["port_open"]) else ("yellow" if st["installed"] else "dim")
        port_txt = "[green]open[/]" if st["port_open"] else "[dim]closed[/]"
        bin_txt = "[green]ok[/]" if st["command_ok"] else "[red]broken[/]"
        tbl.add_row(
            row["id"],
            row["title"],
            row["url"],
            "yes" if st["installed"] else "no",
            port_txt,
            bin_txt,
            f"[{color}]{state}[/]",
        )
    Console().print(tbl)


@service_cmd.command("install")
@click.argument("service_id", required=False, default=None)
@click.option("--all", "install_all", is_flag=True, help="Install all discovered PHOTON services.")
@click.option("--no-start", is_flag=True, help="Install unit files without enabling/starting.")
@click.option("--dry-run", is_flag=True, help="Print generated unit and .desktop files only.")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def service_install_cmd(
    service_id: str | None,
    install_all: bool,
    no_start: bool,
    dry_run: bool,
    as_json: bool,
) -> None:
    """Install and enable systemd --user unit(s) and .desktop launcher(s)."""
    if install_all:
        results = install_all_services(
            enable=not no_start,
            start=not no_start,
            dry_run=dry_run,
        )
        if as_json:
            click.echo(json.dumps({"services": results}, indent=2))
            return
        for res in results:
            status = "dry-run" if dry_run else ("ok" if res["ok"] else "written (systemctl error)")
            click.echo(f"[{res['id']}] {status} -> {res['unit_path']} | {res['desktop_path']}")
        return

    target_id = service_id or "clerkd"
    spec = _find_spec(target_id)
    if spec is None:
        raise click.ClickException(f"Unknown service '{target_id}'. Configure in services.toml.")
    res = install_service(
        spec,
        enable=not no_start,
        start=not no_start,
        dry_run=dry_run,
    )
    if as_json:
        click.echo(json.dumps(res, indent=2))
    else:
        click.echo(f"Unit:    {res['unit_path']}")
        click.echo(f"Desktop: {res['desktop_path']}")
        if dry_run:
            click.echo("\n--- systemd unit ---\n" + res["unit_text"])
            click.echo("--- .desktop ---\n" + res["desktop_text"])
        else:
            click.echo(f"Status: {'ok' if res['ok'] else 'unit written (systemctl reported error)'}")


@service_cmd.command("open")
@click.argument("service_id", default="clerkd")
@click.option("--new", "new_window", is_flag=True, help="Open an additional independent window.")
def service_open_cmd(service_id: str, new_window: bool) -> None:
    """Launch or raise SERVICE_ID in a standalone Alt-Tab native window (photon-app)."""
    spec = _find_spec(service_id)
    if spec is None:
        raise click.ClickException(f"Unknown service '{service_id}'. Run 'clerk service list'.")
    res = launch_service_window(spec, new_window=new_window, detach=True)
    click.echo(f"Launched {spec.title} ({res['url']})")


@service_cmd.command("init-config")
@click.option("--force", is_flag=True, help="Overwrite existing ~/.config/clerk/services.toml.")
def service_init_config_cmd(force: bool) -> None:
    """Write discovered services into ``~/.config/clerk/services.toml`` for easy customization."""
    cfg = load_config()
    dest = cfg.config_dir / "services.toml"
    if dest.exists() and not force:
        raise click.ClickException(f"{dest} already exists (pass --force to overwrite).")
    dest.parent.mkdir(parents=True, exist_ok=True)
    specs = load_services(cfg)
    dest.write_text(render_services_toml(specs), encoding="utf-8")
    click.echo(f"Wrote {len(specs)} service(s) to {dest}")


@service_cmd.command("status")
@click.argument("service_id", default="clerkd")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def service_status_cmd(service_id: str, as_json: bool) -> None:
    """Show systemd --user status for SERVICE_ID."""
    res = service_status(service_id)
    if as_json:
        click.echo(json.dumps(res, indent=2))
    else:
        click.echo(
            f"{res['unit']}: active={res['active_state']} ({res['sub_state'] or '-'}), "
            f"enabled={res['enabled_state'] or '-'}, pid={res['pid']}"
        )


@service_cmd.command("start")
@click.argument("service_id", default="clerkd")
def service_start_cmd(service_id: str) -> None:
    """Start SERVICE_ID via systemctl --user."""
    res = control_service(service_id, "start")
    if not res["ok"]:
        raise click.ClickException(res.get("stderr") or "start failed")
    click.echo(f"Started {service_id}.service")


@service_cmd.command("stop")
@click.argument("service_id", default="clerkd")
def service_stop_cmd(service_id: str) -> None:
    """Stop SERVICE_ID via systemctl --user."""
    res = control_service(service_id, "stop")
    if not res["ok"]:
        raise click.ClickException(res.get("stderr") or "stop failed")
    click.echo(f"Stopped {service_id}.service")


@service_cmd.command("restart")
@click.argument("service_id", default="clerkd")
def service_restart_cmd(service_id: str) -> None:
    """Restart SERVICE_ID via systemctl --user."""
    res = control_service(service_id, "restart")
    if not res["ok"]:
        raise click.ClickException(res.get("stderr") or "restart failed")
    click.echo(f"Restarted {service_id}.service")


@service_cmd.command("logs")
@click.argument("service_id", default="clerkd")
@click.option("-n", "--lines", default=80, show_default=True, help="Number of log lines.")
def service_logs_cmd(service_id: str, lines: int) -> None:
    """Print recent journalctl --user logs for SERVICE_ID."""
    res = service_logs(service_id, lines=lines)
    click.echo(res["logs"] or res.get("stderr") or "(no logs)")


@service_cmd.command("uninstall")
@click.argument("service_id", default="clerkd")
@click.option("--dry-run", is_flag=True, help="Preview files to remove.")
def service_uninstall_cmd(service_id: str, dry_run: bool) -> None:
    """Disable, stop, and remove systemd unit and .desktop files for SERVICE_ID."""
    res = uninstall_service(service_id, dry_run=dry_run)
    click.echo(json.dumps(res, indent=2))
