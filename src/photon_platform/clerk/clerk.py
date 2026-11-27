"""
clerk
"""
import os
from pathlib import Path

import click

from .actions.cli import actions_cmd, do_cmd
from .agents.cli import agents
from .build.cli import build
from .cli_status import focus_cmd, media_cmd, status_cmd, sweep_cmd
from .config import load_config
from .context import determine_context
from .curate.cli import curate
from .doctor import doctor_cmd
from .gather.cli import gather
from .init.cli import init
from .log.cli import log
from .service import service_cmd
from .track.cli import track


@click.group(invoke_without_command=True)
@click.pass_context
def cli(ctx):
    """A command-line tool for situational awareness and context-sensitive operations."""
    ctx.ensure_object(dict)
    context = determine_context(Path(os.getcwd()))
    ctx.obj['context'] = context

    if ctx.invoked_subcommand is None:
        from .navigator.app import ClerkNavigator
        app = ClerkNavigator(context)
        app.run()

@cli.command()
@click.argument("path", default=".", type=click.Path(exists=True))
def navigator(path: str) -> None:
    """Launch the Clerk Navigator TUI."""
    from .navigator.app import ClerkNavigator
    # Ensure we use determine_context to get a proper Context object
    context = determine_context(Path(path).resolve())
    app = ClerkNavigator(context)
    exit_path = app.run()
    if exit_path:
        print(exit_path)

@cli.command("mcp")
def mcp_cmd() -> None:
    """Run the zero-dependency Clerk JSON-RPC 2.0 MCP server over stdio."""
    from .mcp_server import main as run_mcp

    run_mcp()


@cli.command("serve")
@click.option("--host", default=None, help="Bind host (defaults to config server_host).")
@click.option("--port", type=int, default=None, help="Bind port (defaults to config server_port).")
@click.option("--reload", is_flag=True, help="Enable uvicorn auto-reload for development.")
def serve_cmd(host: str | None, port: int | None, reload: bool) -> None:
    """Run the persistent ``clerkd`` FastAPI + Uvicorn ASGI service."""
    try:
        import uvicorn
    except ImportError as exc:
        raise click.ClickException(
            "Server dependencies missing. Install with: uv tool install --editable '.[viewer,server]'"
        ) from exc

    cfg = load_config()
    bind_host = host or cfg.server_host
    bind_port = port or cfg.server_port
    if reload:
        uvicorn.run(
            "photon_platform.clerk.server.app:create_app",
            factory=True,
            host=bind_host,
            port=bind_port,
            reload=True,
            timeout_graceful_shutdown=2,
        )
    else:
        from .server.app import create_app

        uvicorn.run(
            create_app(cfg),
            host=bind_host,
            port=bind_port,
            timeout_graceful_shutdown=2,
        )


@cli.command("ui")
@click.argument("path", required=False, default=None)
@click.option("--new", "new_window", is_flag=True, help="Open a new independent Clerk window.")
@click.option("--slot", default=None, help="Open directly at a named Human-AI focus slot.")
@click.option("--url", default=None, help="Override target clerkd URL.")
@click.option("--width", type=int, default=1480, show_default=True, help="Window width.")
@click.option("--height", type=int, default=920, show_default=True, help="Window height.")
def ui_cmd(
    path: str | None,
    new_window: bool,
    slot: str | None,
    url: str | None,
    width: int,
    height: int,
) -> None:
    """Launch or raise the native Clerk desktop-web window (GTK3 + WebKit2GTK)."""
    from .shell import build_clerk_url, launch_app_shell

    cfg = load_config()
    base_url = url or f"http://{cfg.server_host}:{cfg.server_port}"
    target_url = build_clerk_url(base_url, path=path, slot=slot)
    bundled_icon = Path(__file__).resolve().parent / "web" / "logo.png"
    fallback_icon = Path(__file__).resolve().parents[3] / "docsrc" / "_static" / "logo.png"
    icon_path = (
        str(bundled_icon)
        if bundled_icon.is_file()
        else (str(fallback_icon) if fallback_icon.is_file() else None)
    )
    rc = launch_app_shell(
        url=target_url,
        app_id="org.photon.Clerk",
        title="PHOTON Clerk",
        icon_path=icon_path,
        wm_class="org.photon.Clerk",
        width=width,
        height=height,
        new_window=new_window,
        service_id="clerkd",
    )
    if rc:
        raise SystemExit(rc)


cli.add_command(agents)
cli.add_command(init)
cli.add_command(build)
cli.add_command(curate)
cli.add_command(gather)
cli.add_command(log)
cli.add_command(track)
cli.add_command(navigator)
cli.add_command(status_cmd)
cli.add_command(sweep_cmd)
cli.add_command(media_cmd)
cli.add_command(focus_cmd)
cli.add_command(actions_cmd)
cli.add_command(do_cmd)
cli.add_command(service_cmd)
cli.add_command(doctor_cmd)

if __name__ == '__main__':
    cli()
