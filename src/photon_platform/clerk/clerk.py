"""
clerk
"""
import os
from pathlib import Path

import click

from .agents.cli import agents
from .init.cli import init
from .build.cli import build
from .curate.cli import curate
from .gather.cli import gather
from .log.cli import log
from .track.cli import track
from .actions.cli import actions_cmd, do_cmd
from .cli_status import focus_cmd, media_cmd, status_cmd, sweep_cmd
from .context import determine_context, Context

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

if __name__ == '__main__':
    cli()
