"""Click CLI commands for action discovery (`clerk actions`) and execution (`clerk do`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import click
from rich.console import Console
from rich.table import Table

from ..context import determine_context
from .registry import get_default_registry

__all__ = [
    "actions_cmd",
    "do_cmd",
]


def _parse_kv_params(pairs: tuple[str, ...], raw_json: str | None) -> dict[str, Any]:
    params: dict[str, Any] = {}
    if raw_json:
        loaded = json.loads(raw_json)
        if not isinstance(loaded, dict):
            raise click.BadParameter("--params-json must decode to a JSON object.")
        params.update(loaded)

    for pair in pairs:
        if "=" not in pair:
            raise click.BadParameter(f"Expected key=value format, got {pair!r}")
        key, raw_val = pair.split("=", 1)
        key = key.strip()
        try:
            params[key] = json.loads(raw_val)
        except json.JSONDecodeError:
            params[key] = raw_val
    return params


@click.command("actions")
@click.argument("path", default=".", type=click.Path(exists=True))
@click.option(
    "--all",
    "show_all",
    is_flag=True,
    help="List every registered action regardless of context.",
)
@click.option(
    "--no-interactive",
    is_flag=True,
    help="Exclude interactive GUI actions (matches MCP view).",
)
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON with input schemas.")
def actions_cmd(path: str, show_all: bool, no_interactive: bool, as_json: bool) -> None:
    """List context-aware actions valid at PATH."""
    reg = get_default_registry()
    ctx = determine_context(Path(path).resolve())
    specs = (
        reg.list_all()
        if show_all
        else reg.list_for_context(ctx, include_interactive=not no_interactive)
    )

    if as_json:
        click.echo(
            json.dumps(
                {
                    "path": str(ctx.path),
                    "level": ctx.level,
                    "archetype": ctx.archetype,
                    "count": len(specs),
                    "actions": [s.to_dict() for s in specs],
                },
                indent=2,
            )
        )
        return

    console = Console()
    tbl = Table(title=f"Actions at {ctx.path} ({ctx.level} · {ctx.archetype})")
    tbl.add_column("Action ID", style="bold cyan")
    tbl.add_column("Key", justify="center")
    tbl.add_column("Safety")
    tbl.add_column("Category")
    tbl.add_column("Description")

    safety_style = {"read": "green", "write": "yellow", "interactive": "magenta"}
    for spec in specs:
        color = safety_style.get(spec.safety, "white")
        tbl.add_row(
            spec.id,
            spec.key or "-",
            f"[{color}]{spec.safety}[/]",
            spec.category,
            spec.description,
        )
    console.print(tbl)


@click.command("do")
@click.argument("action_id")
@click.argument("path", default=".", type=click.Path(exists=True))
@click.option(
    "--param",
    "-p",
    "params_kv",
    multiple=True,
    help="Action parameter as key=value (repeatable).",
)
@click.option("--params-json", default=None, help="JSON object of action parameters.")
@click.option(
    "--dry-run",
    is_flag=True,
    help="Preview what the action would do without mutating disk.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON ActionResult.")
def do_cmd(
    action_id: str,
    path: str,
    params_kv: tuple[str, ...],
    params_json: str | None,
    dry_run: bool,
    as_json: bool,
) -> None:
    """Execute a registered Clerk action by ACTION_ID at PATH."""
    reg = get_default_registry()
    ctx = determine_context(Path(path).resolve())
    params = _parse_kv_params(params_kv, params_json)
    res = reg.execute(ctx, action_id, params, dry_run=dry_run)

    if as_json:
        click.echo(json.dumps(res.to_dict(), indent=2))
    else:
        console = Console()
        badge = "[bold green]OK[/]" if res.ok else "[bold red]FAIL[/]"
        console.print(
            f"{badge} [cyan]{res.action_id}[/] ({res.elapsed_ms:.1f} ms) — {res.summary}"
        )
        if res.error:
            console.print(f"[red]Error:[/] {res.error}")
        elif res.data:
            console.print_json(data=res.data)

    if not res.ok:
        raise SystemExit(1)
