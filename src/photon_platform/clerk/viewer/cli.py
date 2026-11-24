"""Command-line interface for ``svxiv`` (``sxiv``-compatible SVG & image viewer)."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from .app import ViewerDependencyError, run_daemon_server, run_standalone
from .daemon import (
    build_open_request,
    default_socket_path,
    is_daemon_running,
    send_daemon_request,
)
from .files import discover_items
from .models import DEFAULT_HEAVY_SVG_KB, PROFILES, THEMES, ViewerConfig
from .renderer import ViewerDisplayError, has_display_env, render_item_to_png


def build_parser() -> argparse.ArgumentParser:
    """Build the ``sxiv``-compatible argument parser for ``svxiv``."""
    parser = argparse.ArgumentParser(
        prog="svxiv",
        description=(
            "High-speed GTK3 + WebKit2GTK SVG & image viewer with custom CSS profiles, "
            "Shadow DOM virtualized thumbnail grid, and sxiv pipeline ergonomics."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Image/SVG files, directories, or '-' to read newline-delimited paths from stdin.",
    )
    parser.add_argument(
        "-t",
        "--thumbnail",
        action="store_true",
        help="Start in virtualized thumbnail grid mode.",
    )
    parser.add_argument(
        "-o",
        "--output",
        action="store_true",
        help="Write marked file paths to stdout when quitting.",
    )
    parser.add_argument(
        "-b",
        "--no-bar",
        action="store_true",
        help="Hide the bottom status bar on launch.",
    )
    parser.add_argument(
        "-f",
        "--fullscreen",
        action="store_true",
        help="Start in fullscreen mode.",
    )
    parser.add_argument(
        "-n",
        "--start",
        type=int,
        default=1,
        metavar="NUM",
        help="Start at 1-based item index NUM (default: 1).",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="Recursively scan directories (skipping .git, .venv, __pycache__, etc.).",
    )
    parser.add_argument(
        "-i",
        "--stdin",
        action="store_true",
        help="Read newline-delimited file paths from stdin.",
    )
    parser.add_argument(
        "--css",
        action="append",
        default=[],
        metavar="PATH",
        help="Inject custom user CSS stylesheet (repeatable; live-reloaded on save).",
    )
    parser.add_argument(
        "--theme",
        choices=THEMES,
        default="dark",
        help="Initial viewport theme (default: dark).",
    )
    parser.add_argument(
        "--profile",
        choices=PROFILES,
        default="auto",
        help="CSS profile cascade mode (default: auto).",
    )
    daemon_group = parser.add_mutually_exclusive_group()
    daemon_group.add_argument(
        "--daemon",
        action="store_true",
        help="Run the warm Unix-socket daemon (when no paths given) or route through it.",
    )
    daemon_group.add_argument(
        "--no-daemon",
        action="store_true",
        help="Bypass any running warm daemon and force a standalone process.",
    )
    parser.add_argument(
        "--socket",
        type=Path,
        default=None,
        help="Override Unix domain socket path for warm daemon communication.",
    )
    parser.add_argument(
        "--render",
        type=Path,
        default=None,
        metavar="OUT.PNG",
        help="Render the target SVG/image offscreen to OUT.PNG and exit.",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=1200,
        help="Target pixel width for --render output (default: 1200).",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=0,
        help="Target pixel height for --render output (0 = derive from SVG viewBox).",
    )
    parser.add_argument(
        "--heavy-kb",
        type=int,
        default=DEFAULT_HEAVY_SVG_KB,
        help=f"Heavy-SVG idle-mount threshold in KB for grid mode (default: {DEFAULT_HEAVY_SVG_KB}).",
    )
    parser.add_argument(
        "--title",
        type=str,
        default=None,
        help="Optional initial window title override.",
    )
    return parser


def parse_config(argv: Sequence[str] | None = None) -> tuple[ViewerConfig, Path | None]:
    """Parse CLI arguments into a :class:`ViewerConfig` and optional socket path."""
    parser = build_parser()
    ns = parser.parse_args(argv)
    config = ViewerConfig(
        paths=list(ns.paths),
        thumbnail_mode=bool(ns.thumbnail),
        output_marked=bool(ns.output),
        hide_bar=bool(ns.no_bar),
        fullscreen=bool(ns.fullscreen),
        start_index=max(1, int(ns.start)),
        recursive=bool(ns.recursive),
        from_stdin=bool(ns.stdin),
        css_files=[Path(p).expanduser().resolve() for p in ns.css],
        theme=str(ns.theme),
        profile=str(ns.profile),
        daemon=bool(ns.daemon),
        no_daemon=bool(ns.no_daemon),
        render_output=Path(ns.render) if ns.render else None,
        render_width=int(ns.width),
        render_height=int(ns.height),
        heavy_svg_kb=int(ns.heavy_kb),
        title=ns.title,
    )
    return config, ns.socket


def emit_marked_paths(marked: Sequence[str], stream: TextIO | None = None) -> None:
    """Write marked paths one per line to ``stream`` (defaults to ``sys.stdout``)."""
    out = stream or sys.stdout
    for path in marked:
        out.write(f"{path}\n")
    out.flush()


def _maybe_reexec_under_xvfb(argv: Sequence[str]) -> int | None:
    """Re-run ``--render`` under ``xvfb-run -a`` automatically when headless."""
    if has_display_env() or os.environ.get("_SVXIV_IN_XVFB") == "1":
        return None
    xvfb_run = shutil.which("xvfb-run")
    if not xvfb_run:
        return None
    env = dict(os.environ)
    env["_SVXIV_IN_XVFB"] = "1"
    cmd = [xvfb_run, "-a", sys.executable, "-m", "photon_platform.clerk.viewer.cli", *argv]
    proc = subprocess.run(cmd, env=env, check=False)
    return proc.returncode


def main(
    argv: Sequence[str] | None = None,
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Entry point for the ``svxiv`` command-line tool.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).
        stdin: Input stream override for ``-i`` / ``-``.
        stdout: Output stream override for ``-o``.
        stderr: Error stream override.

    Returns:
        Process exit status code (``0`` on success).
    """
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr

    config, socket_override = parse_config(raw_argv)
    sock_path = socket_override or default_socket_path()

    # Pure warm-daemon server invocation: `svxiv --daemon` with no paths/stdin/render
    if config.daemon and not config.paths and not config.from_stdin and config.render_output is None:
        try:
            run_daemon_server(socket_path=sock_path)
            return 0
        except (ViewerDependencyError, RuntimeError) as exc:
            err_stream.write(f"svxiv: {exc}\n")
            return 1

    items = discover_items(
        config.paths,
        recursive=config.recursive,
        from_stdin=config.from_stdin,
        stdin_stream=in_stream,
    )
    if not items:
        err_stream.write("svxiv: no supported SVG or image files found.\n")
        return 1

    # Headless offscreen PNG snapshot mode
    if config.render_output is not None:
        idx = max(0, min(len(items) - 1, config.start_index - 1))
        if not has_display_env():
            reexec_rc = _maybe_reexec_under_xvfb(raw_argv)
            if reexec_rc is not None:
                return reexec_rc
        try:
            render_item_to_png(items[idx], config.render_output, config)
            return 0
        except (ViewerDependencyError, ViewerDisplayError, RuntimeError) as exc:
            err_stream.write(f"svxiv: {exc}\n")
            return 1

    # Route through running warm daemon unless --no-daemon is set
    if not config.no_daemon and is_daemon_running(sock_path):
        try:
            req = build_open_request([str(item.path) for item in items], config)
            reply = send_daemon_request(req, socket_path=sock_path, timeout=None)
            if not reply.get("ok"):
                err_stream.write(f"svxiv daemon error: {reply.get('error', 'unknown')}\n")
                return int(reply.get("exit_code", 1))
            if config.output_marked:
                emit_marked_paths(reply.get("marked", []), out_stream)
            return int(reply.get("exit_code", 0))
        except OSError:
            # Daemon disappeared mid-flight; fall through cleanly to standalone launch
            pass

    try:
        marked = run_standalone(items, config)
    except ViewerDependencyError as exc:
        err_stream.write(f"svxiv: {exc}\n")
        return 1

    if config.output_marked:
        emit_marked_paths(marked, out_stream)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

__all__ = [
    "build_parser",
    "emit_marked_paths",
    "main",
    "parse_config",
]
