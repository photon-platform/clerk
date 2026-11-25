"""Click CLI commands for situational awareness (`status`, `sweep`, `media`, `focus`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .census import inspect_node, sweep_workspace
from .config import load_config
from .focus import DEFAULT_SLOT, clear_focus, get_focus, list_focus_slots, set_focus
from .media import MEDIA_KINDS, MEDIA_PRESETS, open_in_mpv, open_in_svxiv, query_media

__all__ = [
    "focus_cmd",
    "media_cmd",
    "status_cmd",
    "sweep_cmd",
]


def _echo_json(payload: Any) -> None:
    click.echo(json.dumps(payload, indent=2))


def _render_status_rich(report: dict[str, Any]) -> None:
    console = Console()
    ctx = report["context"]
    level = ctx["level"]

    header_lines = [
        f"[bold cyan]Path:[/] {ctx['path']}",
        f"[bold cyan]Level:[/] {level}   [bold cyan]Archetype:[/] {ctx['archetype']}",
    ]
    if ctx.get("org_name"):
        header_lines.append(
            f"[bold cyan]Org:[/] {ctx['org_name']}"
            + (f"   [bold cyan]Repo:[/] {ctx['repo_name']}" if ctx.get("repo_name") else "")
            + (f"   [bold cyan]Subtree:[/] {ctx['subtree']}" if ctx.get("subtree") else "")
        )
    if ctx.get("git_branch"):
        dirty_badge = "[bold yellow]dirty[/]" if ctx.get("is_dirty") else "[green]clean[/]"
        header_lines.append(f"[bold cyan]Git:[/] {ctx['git_branch']} ({dirty_badge})")
    if ctx.get("capabilities"):
        header_lines.append(f"[bold cyan]Capabilities:[/] {', '.join(ctx['capabilities'])}")
    if ctx.get("health_flags"):
        header_lines.append(f"[bold yellow]Health:[/] {', '.join(ctx['health_flags'])}")
    if ctx.get("governing_skills"):
        header_lines.append(f"[bold magenta]Skills:[/] {', '.join(ctx['governing_skills'])}")
    if ctx.get("companion_mcp_servers"):
        header_lines.append(
            f"[bold magenta]MCP Servers:[/] {', '.join(ctx['companion_mcp_servers'])}"
        )

    console.print(Panel("\n".join(header_lines), title="CLERK STATUS", border_style="yellow"))

    if "workspace" in report:
        ws = report["workspace"]
        tbl = Table(title=f"Organizations ({ws['total_repos']} repos in {ws['elapsed_ms']} ms)")
        tbl.add_column("Org", style="bold cyan")
        tbl.add_column("Repos", justify="right")
        tbl.add_column("Dirty", justify="right")
        tbl.add_column("Branch", justify="right")
        tbl.add_column("Ahead", justify="right")
        tbl.add_column("Docs Miss", justify="right")
        tbl.add_column("Docs Stale", justify="right")
        tbl.add_column("Todos", justify="right")
        for org in ws["orgs"]:
            tbl.add_row(
                org["org"],
                str(org["repo_count"]),
                f"[yellow]{org['dirty_count']}[/]" if org["dirty_count"] else "0",
                f"[magenta]{org['non_main_count']}[/]" if org["non_main_count"] else "0",
                f"[cyan]{org['ahead_count']}[/]" if org["ahead_count"] else "0",
                f"[red]{org['missing_docs_count']}[/]" if org["missing_docs_count"] else "0",
                f"[yellow]{org['stale_docs_count']}[/]" if org["stale_docs_count"] else "0",
                str(org["todo_count"] + org["org_todo_count"]),
            )
        console.print(tbl)
    elif "org" in report:
        org = report["org"]
        arch_str = ", ".join(f"{k}:{v}" for k, v in org.get("archetype_counts", {}).items())
        console.print(
            f"Repos: [bold]{org.get('repo_count', 0)}[/] | "
            f"Dirty: [yellow]{org.get('dirty_count', 0)}[/] | "
            f"Non-main: [magenta]{org.get('non_main_count', 0)}[/] | "
            f"Missing docs: [red]{org.get('missing_docs_count', 0)}[/] | "
            f"Stale docs: [yellow]{org.get('stale_docs_count', 0)}[/]\n"
            f"Archetypes: {arch_str}"
        )
    elif "repo" in report:
        repo = report["repo"]
        tbl = Table(show_header=False, box=None)
        tbl.add_column("Key", style="bold cyan")
        tbl.add_column("Val")
        if repo.get("version"):
            tbl.add_row("Version", f"{repo['version']} (tag: {repo.get('latest_tag') or '-'})")
        if repo.get("description"):
            tbl.add_row("Description", repo["description"])
        tbl.add_row(
            "Docs",
            f"{repo['docs_status']} (rst: {repo['docsrc_rst_count']}, svgs: {repo['svg_count']})",
        )
        tbl.add_row(
            "Code",
            f"py: {repo['py_file_count']}, tests: {repo['test_file_count']}, "
            f"todos: {repo['todo_count']}, latest log: {repo.get('latest_log_date') or '-'}",
        )
        if repo["folio_png_count"] or repo["pdf_count"]:
            tbl.add_row(
                "Codex",
                f"pdfs: {repo['pdf_count']}, folios: {repo['folio_png_count']} png / "
                f"{repo['folio_rst_count']} rst, reviews: {repo['folio_review_stats'] or '-'}",
            )
        if repo["video_package_count"]:
            tbl.add_row(
                "Studio",
                f"packages: {repo['video_package_count']}, published: {repo['youtube_published_count']}",
            )
        if repo.get("press_series") or repo.get("press_stage"):
            tbl.add_row("Press", f"{repo.get('press_series') or '-'} / {repo.get('press_stage') or '-'}")
        if repo.get("last_commit_subject"):
            tbl.add_row("Last Commit", repo["last_commit_subject"])
        console.print(tbl)


@click.command("status")
@click.argument("path", default=".", type=click.Path(exists=True))
@click.option("--children", is_flag=True, help="Include child repos/entries in output.")
@click.option("--refresh", is_flag=True, help="Bypass SQLite cache and rescan repositories.")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def status_cmd(path: str, children: bool, refresh: bool, as_json: bool) -> None:
    """Show situational awareness for any workspace, org, repo, subtree, file, or OS folder."""
    report = inspect_node(path, include_children=children, refresh=refresh)
    if as_json:
        _echo_json(report)
    else:
        _render_status_rich(report)


@click.command("sweep")
@click.option("--org", default=None, help="Limit sweep to a single organization (e.g. geometor).")
@click.option("--dirty", is_flag=True, help="Only repos with uncommitted changes.")
@click.option("--non-main", is_flag=True, help="Only repos not on main/master.")
@click.option("--ahead", is_flag=True, help="Only repos with unpushed commits.")
@click.option("--missing-docs", is_flag=True, help="Only repos with docsrc/ missing built docs/.")
@click.option("--stale-docs", is_flag=True, help="Only repos whose docsrc/ is newer than docs/.")
@click.option("--has-todos", is_flag=True, help="Only repos with open todo entries.")
@click.option("--attention", is_flag=True, help="Only repos with any active health flag.")
@click.option("--type", "archetype", default=None, help="Filter by archetype (codex, code, etc.).")
@click.option("--cap", "capability", default=None, help="Filter by capability (studio_video, etc.).")
@click.option("--query", "-q", default=None, help="Substring filter on org/name/description.")
@click.option(
    "--sort",
    "sort_by",
    type=click.Choice(["name", "recent", "dirty", "health", "archetype"]),
    default="health",
    show_default=True,
    help="Sort order for matched repos.",
)
@click.option("--refresh", is_flag=True, help="Force rescan bypassing SQLite mtime cache.")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def sweep_cmd(
    org: str | None,
    dirty: bool,
    non_main: bool,
    ahead: bool,
    missing_docs: bool,
    stale_docs: bool,
    has_todos: bool,
    attention: bool,
    archetype: str | None,
    capability: str | None,
    query: str | None,
    sort_by: str,
    refresh: bool,
    as_json: bool,
) -> None:
    """Sweep repositories across all organizations using the fast mtime-cached census."""
    res = sweep_workspace(
        org=org,
        dirty=dirty,
        non_main=non_main,
        ahead=ahead,
        missing_docs=missing_docs,
        stale_docs=stale_docs,
        has_todos=has_todos,
        needs_attention=attention,
        archetype=archetype,
        capability=capability,
        query=query,
        sort_by=sort_by,
        refresh=refresh,
    )
    if as_json:
        _echo_json(res.to_dict())
        return

    console = Console()
    tbl = Table(
        title=(
            f"Clerk Sweep — {res.matched_repos}/{res.total_repos} repos "
            f"({res.elapsed_ms:.0f} ms, cache {res.cache_hits} hit / {res.cache_misses} scan)"
        )
    )
    tbl.add_column("Repo", style="bold cyan")
    tbl.add_column("Type")
    tbl.add_column("Branch")
    tbl.add_column("Dirty", justify="right")
    tbl.add_column("Docs")
    tbl.add_column("Todos", justify="right")
    tbl.add_column("Health Flags")

    for r in res.repos:
        branch_txt = (
            f"[magenta]{r.branch}[/]"
            if r.branch and r.branch not in {"main", "master"}
            else (r.branch or "-")
        )
        dirty_txt = f"[yellow]{r.dirty_count}[/]" if r.dirty_count else "[dim]0[/]"
        docs_color = {
            "fresh": "green",
            "stale": "yellow",
            "missing": "red",
            "none": "dim",
        }.get(r.docs_status, "white")
        tbl.add_row(
            f"{r.org}/{r.name}",
            r.archetype,
            branch_txt,
            dirty_txt,
            f"[{docs_color}]{r.docs_status}[/]",
            str(r.todo_count) if r.todo_count else "[dim]0[/]",
            ", ".join(r.health_flags) or "[green]ok[/]",
        )

    console.print(tbl)


@click.command("media")
@click.argument("kind", default="images", type=click.Choice(MEDIA_KINDS))
@click.argument("path", default=".", type=click.Path(exists=True))
@click.option(
    "--preset",
    type=click.Choice(MEDIA_PRESETS),
    default="all",
    show_default=True,
    help="Domain filter preset for graphics/codex scans.",
)
@click.option("--pattern", "-p", default=None, help="Substring or glob filter on relative path.")
@click.option("--no-recursive", is_flag=True, help="Only inspect immediate children of PATH.")
@click.option("--exif", is_flag=True, help="Include exiftool metadata in output.")
@click.option("--limit", type=int, default=None, help="Maximum number of items to return.")
@click.option("--open", "open_viewer", is_flag=True, help="Open matched items in svxiv/mpv.")
@click.option("--select", "select_marked", is_flag=True, help="Open svxiv -t -o and output marked.")
@click.option("--pin", is_flag=True, help="Pin matched (or marked with --select) items to focus.")
@click.option("--slot", default=DEFAULT_SLOT, show_default=True, help="Focus slot when --pin used.")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def media_cmd(
    kind: str,
    path: str,
    preset: str,
    pattern: str | None,
    no_recursive: bool,
    exif: bool,
    limit: int | None,
    open_viewer: bool,
    select_marked: bool,
    pin: bool,
    slot: str,
    as_json: bool,
) -> None:
    """Recursively query, preview, or visually select SVGs, images, videos, audio, and docs."""
    res = query_media(
        path,
        kind=kind,
        preset=preset,
        pattern=pattern,
        recursive=not no_recursive,
        include_exif=exif,
        limit=limit,
    )
    paths = [item.path for item in res.items]

    if select_marked or open_viewer:
        if kind in {"images", "svgs", "rasters", "all"}:
            marked = open_in_svxiv(paths, thumbnail=True, output_marked=select_marked)
            if select_marked:
                if pin and marked:
                    set_focus(marked[0], selected_paths=marked, slot=slot, source="cli")
                if as_json:
                    _echo_json({"marked": [str(p) for p in marked], "count": len(marked)})
                else:
                    for p in marked:
                        click.echo(str(p))
                return
        elif kind in {"videos", "audio"}:
            open_in_mpv(paths)
            return

    if pin and paths:
        set_focus(Path(path).resolve(), selected_paths=paths, slot=slot, source="cli")

    if as_json:
        _echo_json(res.to_dict())
        return

    console = Console()
    summary = ", ".join(f"{k}:{v}" for k, v in sorted(res.counts_by_type.items())) or "none"
    console.print(
        f"[bold cyan]{res.root}[/] — [bold]{res.total_matched}[/] matched ({summary})"
        + (" [yellow](truncated)[/]" if res.truncated else "")
    )
    for item in res.items[:50]:
        console.print(f"  [dim]{item.media_type:6}[/] {item.rel_path}")
    if len(res.items) > 50:
        console.print(f"  [dim]... and {len(res.items) - 50} more (use --json or --open)[/]")


@click.group("focus")
def focus_cmd() -> None:
    """Inspect and manage named Human-AI focus slots (`~/.local/state/clerk/focus.json`)."""


@focus_cmd.command("show")
@click.option("--slot", default=DEFAULT_SLOT, show_default=True, help="Focus slot name.")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def focus_show(slot: str, as_json: bool) -> None:
    """Display the current contents of a focus slot."""
    entry = get_focus(slot)
    if as_json:
        _echo_json(entry.to_dict() if entry else {"slot": slot, "empty": True})
        return
    if entry is None:
        click.echo(f"Focus slot '{slot}' is empty.")
        return
    console = Console()
    lines = [
        f"[bold cyan]Slot:[/] {entry.slot}   [bold cyan]Source:[/] {entry.source}",
        f"[bold cyan]Path:[/] {entry.path or '-'}",
        f"[bold cyan]Updated:[/] {entry.updated_at}",
    ]
    if entry.note:
        lines.append(f"[bold cyan]Note:[/] {entry.note}")
    if entry.selected_paths:
        lines.append(f"[bold cyan]Selected ({len(entry.selected_paths)}):[/]")
        for p in entry.selected_paths[:10]:
            lines.append(f"  • {p}")
    console.print(Panel("\n".join(lines), title="CLERK FOCUS", border_style="cyan"))


@focus_cmd.command("path")
@click.option("--slot", default=DEFAULT_SLOT, show_default=True, help="Focus slot name.")
def focus_path(slot: str) -> None:
    """Print the raw focused path for shell jump wrappers (`cg`)."""
    entry = get_focus(slot)
    if entry and entry.path:
        click.echo(entry.path)


@focus_cmd.command("set")
@click.argument("path", default=".", type=click.Path(exists=True))
@click.option("--selected", "-s", multiple=True, type=click.Path(exists=True), help="Selected items.")
@click.option("--note", "-n", default=None, help="Optional handoff note for human or AI.")
@click.option("--slot", default=DEFAULT_SLOT, show_default=True, help="Named focus slot.")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def focus_set(
    path: str,
    selected: tuple[str, ...],
    note: str | None,
    slot: str,
    as_json: bool,
) -> None:
    """Pin a directory/file and optional selection into a focus slot."""
    entry = set_focus(path, selected_paths=selected, note=note, slot=slot, source="cli")
    if as_json:
        _echo_json(entry.to_dict())
    else:
        click.echo(f"Pinned [{entry.slot}] -> {entry.path}")


@focus_cmd.command("list")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def focus_list(as_json: bool) -> None:
    """List all populated focus slots."""
    slots = list_focus_slots()
    if as_json:
        _echo_json({k: v.to_dict() for k, v in slots.items()})
        return
    if not slots:
        click.echo("No focus slots populated.")
        return
    tbl = Table(title="Clerk Focus Slots")
    tbl.add_column("Slot", style="bold cyan")
    tbl.add_column("Path")
    tbl.add_column("Selected", justify="right")
    tbl.add_column("Source")
    tbl.add_column("Note")
    for name, entry in slots.items():
        tbl.add_row(
            name,
            entry.path or "-",
            str(len(entry.selected_paths)),
            entry.source,
            entry.note or "-",
        )
    Console().print(tbl)


@focus_cmd.command("clear")
@click.option("--slot", default=DEFAULT_SLOT, show_default=True, help="Slot to clear.")
@click.option("--all", "clear_all", is_flag=True, help="Clear all focus slots.")
@click.option("--json", "as_json", is_flag=True, help="Emit structured JSON.")
def focus_clear(slot: str, clear_all: bool, as_json: bool) -> None:
    """Clear a named focus slot (or all slots with --all)."""
    removed = clear_focus(None if clear_all else slot)
    if as_json:
        _echo_json({"cleared": removed, "slot": None if clear_all else slot})
    else:
        target = "all slots" if clear_all else f"slot '{slot}'"
        click.echo(f"Cleared {target}." if removed else f"Nothing to clear in {target}.")


def get_default_config_summary() -> dict[str, Any]:
    """Return resolved configuration dict (helper for future diagnostics)."""
    return load_config().to_dict()
