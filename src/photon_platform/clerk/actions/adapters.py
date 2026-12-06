"""Thin ecosystem adapters wiring publish, studio, svxiv, pytest, ruff, and openers into Clerk."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..config import load_config, resolve_opener
from ..context import Context
from ..media import MEDIA_PRESETS, open_in_svxiv, query_media
from .registry import ActionRegistry, ActionResult, ActionSpec

__all__ = ["register_adapter_actions"]

_ALL_PROJECT_LEVELS = frozenset({"repo", "subtree", "file"})


def _repo_root(ctx: Context) -> Path:
    return ctx.project_root or (ctx.path.parent if ctx.path.is_file() else ctx.path)


def _find_tool(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    candidate = Path.home() / ".local" / "bin" / name
    return str(candidate) if candidate.is_file() else None


def _run_subprocess_action(
    action_id: str,
    cmd: list[str],
    cwd: Path,
    *,
    dry_run: bool = False,
    timeout: int = 180,
) -> ActionResult:
    if dry_run:
        return ActionResult(
            ok=True,
            action_id=action_id,
            path=str(cwd),
            dry_run=True,
            summary=f"[dry-run] Would run: {' '.join(cmd)}",
            data={"command": cmd, "cwd": str(cwd)},
        )
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return ActionResult(
            ok=False,
            action_id=action_id,
            path=str(cwd),
            dry_run=False,
            error=str(exc),
            data={"command": cmd},
        )

    parsed_json: dict[str, Any] | None = None
    out = proc.stdout.strip()
    if out.startswith("{") and out.endswith("}"):
        try:
            obj = json.loads(out)
            if isinstance(obj, dict):
                parsed_json = obj
        except json.JSONDecodeError:
            parsed_json = None

    ok = proc.returncode == 0
    if parsed_json is not None and "ok" in parsed_json:
        ok = bool(parsed_json["ok"]) and ok

    tail = "\n".join((proc.stdout + "\n" + proc.stderr).strip().splitlines()[-25:])
    return ActionResult(
        ok=ok,
        action_id=action_id,
        path=str(cwd),
        dry_run=False,
        summary=f"{action_id}: {'ok' if ok else f'failed (rc={proc.returncode})'}",
        data={
            "command": cmd,
            "returncode": proc.returncode,
            "parsed": parsed_json,
            "output_tail": tail,
        },
        error=None if ok else (proc.stderr.strip() or tail or f"exit code {proc.returncode}"),
    )


def _handle_publish_build(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    root = _repo_root(ctx)
    pub_bin = _find_tool("publish")
    if not pub_bin:
        return ActionResult(
            ok=False,
            action_id="publish.build",
            path=str(root),
            dry_run=dry_run,
            error="publish executable not found on PATH or ~/.local/bin",
        )
    cmd = [pub_bin, "build", "--repo", str(root), "--json"]
    if params.get("clean"):
        cmd.append("--clean")
    if params.get("jobs"):
        cmd.extend(["-j", str(int(params["jobs"]))])
    return _run_subprocess_action("publish.build", cmd, root, dry_run=dry_run, timeout=300)


def _handle_publish_clean(ctx: Context, _params: dict[str, Any], dry_run: bool) -> ActionResult:
    root = _repo_root(ctx)
    pub_bin = _find_tool("publish")
    if not pub_bin:
        return ActionResult(
            ok=False,
            action_id="publish.clean",
            path=str(root),
            dry_run=dry_run,
            error="publish executable not found",
        )
    return _run_subprocess_action(
        "publish.clean", [pub_bin, "clean", "--repo", str(root)], root, dry_run=dry_run
    )


def _handle_publish_epub(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    root = _repo_root(ctx)
    pub_bin = _find_tool("publish")
    if not pub_bin:
        return ActionResult(
            ok=False,
            action_id="publish.epub",
            path=str(root),
            dry_run=dry_run,
            error="publish executable not found",
        )
    cmd = [pub_bin, "epub", "--repo", str(root)]
    if params.get("book"):
        cmd.extend(["--book", str(params["book"])])
    return _run_subprocess_action("publish.epub", cmd, root, dry_run=dry_run, timeout=300)


def _handle_publish_folio_links(
    ctx: Context, params: dict[str, Any], dry_run: bool
) -> ActionResult:
    root = _repo_root(ctx)
    pub_bin = _find_tool("publish")
    if not pub_bin:
        return ActionResult(
            ok=False,
            action_id="publish.folio_links",
            path=str(root),
            dry_run=dry_run,
            error="publish executable not found",
        )
    cmd = [pub_bin, "folio-links", "--repo", str(root)]
    if params.get("optimize_scans"):
        cmd.append("--optimize-scans")
    return _run_subprocess_action("publish.folio_links", cmd, root, dry_run=dry_run)


def _handle_publish_site(
    ctx: Context, params: dict[str, Any], dry_run: bool
) -> ActionResult:
    """Open this repository's built website served via ``clerkd`` ``/site/<org>/<repo>/``."""
    from ..launchers import launch_site_viewer

    root = _repo_root(ctx)
    target = str(params.get("target") or "app")
    subpath = str(params.get("subpath") or "")
    res = launch_site_viewer(
        root,
        target=target,
        subpath=subpath,
        dry_run=dry_run,
    )
    if not res.get("ok"):
        return ActionResult(
            ok=False,
            action_id="publish.site",
            path=str(root),
            dry_run=dry_run,
            error=str(res.get("error") or "Unable to open built website"),
            data=res,
        )
    prefix = "[dry-run] Would open" if dry_run else "Opened"
    return ActionResult(
        ok=True,
        action_id="publish.site",
        path=str(root),
        dry_run=dry_run,
        summary=f"{prefix} website for {root.name} ({target}): {res.get('url', '')}",
        data=res,
    )


def _handle_publish_serve(
    ctx: Context, params: dict[str, Any], dry_run: bool
) -> ActionResult:
    """Serve ``docs/`` via ``publish serve`` on the first open port >= 8000."""
    root = _repo_root(ctx)
    pub_bin = _find_tool("publish")
    if not pub_bin:
        return ActionResult(
            ok=False,
            action_id="publish.serve",
            path=str(root),
            dry_run=dry_run,
            error="publish executable not found on PATH or ~/.local/bin",
        )
    cmd = [pub_bin, "serve", "--repo", str(root)]
    if params.get("port"):
        cmd.extend(["--port", str(int(params["port"]))])
    if params.get("build"):
        cmd.append("--build")
    if dry_run:
        return ActionResult(
            ok=True,
            action_id="publish.serve",
            path=str(root),
            dry_run=True,
            summary=f"[dry-run] Would run: {' '.join(cmd)}",
            data={"command": cmd},
        )
    subprocess.Popen(
        cmd,
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return ActionResult(
        ok=True,
        action_id="publish.serve",
        path=str(root),
        dry_run=False,
        summary=f"Launched publish serve for {root.name}",
        data={"command": cmd},
    )


def _handle_publish_folio_ui(
    ctx: Context, params: dict[str, Any], dry_run: bool
) -> ActionResult:
    """Start (or reuse) ``publish folio`` for this codex and open it in ``photon-app`` or browser."""
    from ..launchers import launch_folio_viewer

    root = _repo_root(ctx)
    target = str(params.get("target") or "app")
    raw_port = params.get("port")
    port = int(raw_port) if raw_port is not None else None
    res = launch_folio_viewer(
        root,
        target=target,
        port=port,
        dry_run=dry_run,
    )
    if not res.get("ok"):
        return ActionResult(
            ok=False,
            action_id="publish.folio",
            path=str(root),
            dry_run=dry_run,
            error=str(res.get("error") or "Failed to launch Folio Review"),
            data=res,
        )
    url = str(res.get("url") or "")
    reused_note = " (reused running server)" if res.get("reused") else ""
    prefix = "[dry-run] Would open" if dry_run else "Opened"
    return ActionResult(
        ok=True,
        action_id="publish.folio",
        path=str(root),
        dry_run=dry_run,
        summary=f"{prefix} Folio Review for {root.name} at {url}{reused_note}",
        data=res,
    )


def _handle_clerk_doctor(ctx: Context, _params: dict[str, Any], dry_run: bool) -> ActionResult:
    from ..doctor import run_doctor

    report = run_doctor()
    return ActionResult(
        ok=bool(report["ok"]),
        action_id="clerk.doctor",
        path=str(ctx.path),
        dry_run=dry_run,
        summary=(
            "Workspace doctor: all checks passed"
            if report["ok"]
            else f"Workspace doctor: {len(report['issues'])} issue(s)"
        ),
        data=report,
    )


def _handle_publish_social_banner(
    ctx: Context, params: dict[str, Any], dry_run: bool
) -> ActionResult:
    root = _repo_root(ctx)
    pub_bin = _find_tool("publish")
    if not pub_bin:
        return ActionResult(
            ok=False,
            action_id="publish.social_banner",
            path=str(root),
            dry_run=dry_run,
            error="publish executable not found",
        )
    cmd = [pub_bin, "social-banner", "--repo", str(root)]
    if params.get("force"):
        cmd.append("--force")
    return _run_subprocess_action("publish.social_banner", cmd, root, dry_run=dry_run)


def _handle_studio_cmd(
    action_id: str, subcmd: list[str], ctx: Context, dry_run: bool
) -> ActionResult:
    root = _repo_root(ctx)
    studio_bin = _find_tool("studio")
    if not studio_bin:
        return ActionResult(
            ok=False,
            action_id=action_id,
            path=str(root),
            dry_run=dry_run,
            error="studio executable not found on PATH or ~/.local/bin",
        )
    return _run_subprocess_action(action_id, [studio_bin, *subcmd], root, dry_run=dry_run)


def _handle_dev_pytest(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    root = _repo_root(ctx)
    uv_bin = _find_tool("uv")
    pytest_bin = _find_tool("pytest")
    target = str(params["target"]) if params.get("target") else None

    if uv_bin and (root / ".venv").exists():
        cmd = [uv_bin, "run", "--no-sync", "pytest", "-q"]
    elif pytest_bin:
        cmd = [pytest_bin, "-q"]
    else:
        return ActionResult(
            ok=False,
            action_id="dev.pytest",
            path=str(root),
            dry_run=dry_run,
            error="Neither uv nor pytest found on PATH",
        )
    if target:
        cmd.append(target)
    return _run_subprocess_action("dev.pytest", cmd, root, dry_run=dry_run, timeout=300)


def _handle_dev_ruff(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    root = _repo_root(ctx)
    ruff_bin = _find_tool("ruff")
    if not ruff_bin:
        return ActionResult(
            ok=False,
            action_id="dev.ruff",
            path=str(root),
            dry_run=dry_run,
            error="ruff executable not found",
        )
    cmd = [ruff_bin, "check"]
    if params.get("fix"):
        cmd.append("--fix")
    for folder in ("src", "tests"):
        if (root / folder).is_dir():
            cmd.append(folder)
    return _run_subprocess_action("dev.ruff", cmd, root, dry_run=dry_run)


def _handle_media_svg_render(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    svg_path = Path(str(params.get("svg_path") or ctx.path)).expanduser().resolve()
    if not svg_path.is_file():
        return ActionResult(
            ok=False,
            action_id="media.svg.render",
            path=str(svg_path),
            dry_run=dry_run,
            error=f"SVG file not found: {svg_path}",
        )
    out_png = Path(str(params["output"])).expanduser().resolve()
    theme = str(params.get("theme", "dark"))
    profile = str(params.get("profile", "auto"))
    width = int(params.get("width", 1200))
    height = int(params.get("height", 0))
    css_files = [Path(p).expanduser().resolve() for p in (params.get("css") or [])]

    if dry_run:
        return ActionResult(
            ok=True,
            action_id="media.svg.render",
            path=str(svg_path),
            dry_run=True,
            summary=f"[dry-run] Would render {svg_path.name} -> {out_png} ({theme}, {width}px)",
            data={"svg_path": str(svg_path), "output": str(out_png), "theme": theme},
        )

    svxiv_bin = _find_tool("svxiv")
    if not svxiv_bin:
        return ActionResult(
            ok=False,
            action_id="media.svg.render",
            path=str(svg_path),
            dry_run=False,
            error="svxiv executable not found",
        )
    cmd = [
        svxiv_bin,
        "--render",
        str(out_png),
        "--theme",
        theme,
        "--profile",
        profile,
        "--width",
        str(width),
        "--height",
        str(height),
    ]
    for css in css_files:
        cmd.extend(["--css", str(css)])
    cmd.append(str(svg_path))

    res = _run_subprocess_action("media.svg.render", cmd, svg_path.parent, dry_run=False)
    if res.ok:
        size = out_png.stat().st_size if out_png.is_file() else 0
        return ActionResult(
            ok=out_png.is_file() and size > 0,
            action_id="media.svg.render",
            path=str(svg_path),
            dry_run=False,
            summary=f"Rendered {svg_path.name} -> {out_png} ({size} bytes)",
            data={"svg_path": str(svg_path), "output": str(out_png), "size_bytes": size},
        )
    return res


def _handle_media_images_view(ctx: Context, params: dict[str, Any], dry_run: bool) -> ActionResult:
    preset = str(params.get("preset", "all"))
    res = query_media(ctx.path, kind="images", preset=preset, recursive=True)
    paths = [item.path for item in res.items]
    if dry_run:
        return ActionResult(
            ok=True,
            action_id="media.images.view",
            path=str(ctx.path),
            dry_run=True,
            summary=f"[dry-run] Would open {len(paths)} image/SVG item(s) in svxiv",
            data={"count": len(paths), "preset": preset},
        )
    marked = open_in_svxiv(paths, thumbnail=True, output_marked=bool(params.get("select", False)))
    return ActionResult(
        ok=True,
        action_id="media.images.view",
        path=str(ctx.path),
        dry_run=False,
        summary=f"Opened {len(paths)} item(s) in svxiv ({len(marked)} marked)",
        data={"count": len(paths), "marked": [str(p) for p in marked]},
    )


def _handle_open_default(ctx: Context, _params: dict[str, Any], dry_run: bool) -> ActionResult:
    rule = resolve_opener(ctx.path)
    cmd = [*rule.command, str(ctx.path)]
    if dry_run:
        return ActionResult(
            ok=True,
            action_id="open.default",
            path=str(ctx.path),
            dry_run=True,
            summary=f"[dry-run] Would open via {rule.name}: {' '.join(cmd)}",
            data={"rule": rule.to_dict(), "command": cmd},
        )
    if rule.detach:
        subprocess.Popen(cmd, start_new_session=True)
        return ActionResult(
            ok=True,
            action_id="open.default",
            path=str(ctx.path),
            dry_run=False,
            summary=f"Launched {rule.name} for {ctx.path.name}",
            data={"rule": rule.name, "command": cmd},
        )
    proc = subprocess.run(cmd, check=False)
    return ActionResult(
        ok=proc.returncode == 0,
        action_id="open.default",
        path=str(ctx.path),
        dry_run=False,
        summary=f"Opened {ctx.path.name} with {rule.name}",
        data={"rule": rule.name, "returncode": proc.returncode},
    )


def _handle_open_editor(ctx: Context, _params: dict[str, Any], dry_run: bool) -> ActionResult:
    cfg = load_config()
    cmd = [cfg.editor, str(ctx.path)]
    if dry_run:
        return ActionResult(
            ok=True,
            action_id="open.editor",
            path=str(ctx.path),
            dry_run=True,
            summary=f"[dry-run] Would launch: {' '.join(cmd)}",
            data={"command": cmd},
        )
    proc = subprocess.run(cmd, check=False)
    return ActionResult(
        ok=proc.returncode == 0,
        action_id="open.editor",
        path=str(ctx.path),
        dry_run=False,
        summary=f"Edited {ctx.path.name} in {cfg.editor}",
        data={"command": cmd, "returncode": proc.returncode},
    )


def register_adapter_actions(registry: ActionRegistry) -> None:
    """Register all external PHOTON/GEOMETOR ecosystem tool adapters on ``registry``."""
    registry.register(
        ActionSpec(
            id="publish.build",
            title="Build Sphinx Docs (publish)",
            description="Compile Sphinx HTML documentation from docsrc/ into docs/.",
            category="docs",
            group="docs",
            scope="repo",
            prominence="primary",
            mnemonic="b",
            key="b",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"sphinx_docs"}),
            safety="write",
            input_schema={
                "type": "object",
                "properties": {
                    "clean": {"type": "boolean", "default": False, "description": "Clean docs/ before building."},
                    "jobs": {"type": "integer", "description": "Parallel Sphinx build workers."},
                },
            },
            handler=_handle_publish_build,
        )
    )
    registry.register(
        ActionSpec(
            id="publish.clean",
            title="Clean Sphinx Output (publish)",
            description="Remove generated docs/ and docsrc/modules/api/ directories.",
            category="docs",
            group="docs",
            scope="repo",
            danger=True,
            prominence="secondary",
            mnemonic="c",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"sphinx_docs"}),
            safety="write",
            handler=_handle_publish_clean,
        )
    )
    registry.register(
        ActionSpec(
            id="publish.epub",
            title="Build EPUB 3 Edition (publish)",
            description="Compile EPUB 3 book codex edition via photon-platform/publish.",
            category="docs",
            group="docs",
            scope="repo",
            prominence="secondary",
            mnemonic="e",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"book_codex"}),
            safety="write",
            input_schema={
                "type": "object",
                "properties": {
                    "book": {"type": "string", "description": "Optional book subtree slug."},
                },
            },
            handler=_handle_publish_epub,
        )
    )
    registry.register(
        ActionSpec(
            id="publish.folio_links",
            title="Audit Folio Links (publish)",
            description="Verify primary-source folio badges, directives, and scan references.",
            category="docs",
            group="docs",
            scope="repo",
            prominence="primary",
            mnemonic="f",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"folio_scans"}),
            safety="read",
            input_schema={
                "type": "object",
                "properties": {
                    "optimize_scans": {"type": "boolean", "default": False, "description": "Optimize scan PNG sizes."},
                },
            },
            handler=_handle_publish_folio_links,
        )
    )
    registry.register(
        ActionSpec(
            id="publish.social_banner",
            title="Generate Social Banners (publish)",
            description="Render 1280x640 social preview PNG banners under docsrc/_static/social/.",
            category="docs",
            group="docs",
            scope="repo",
            prominence="secondary",
            mnemonic="s",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"sphinx_docs"}),
            safety="write",
            input_schema={
                "type": "object",
                "properties": {
                    "force": {"type": "boolean", "default": False, "description": "Force regenerate all banners."},
                },
            },
            handler=_handle_publish_social_banner,
        )
    )
    registry.register(
        ActionSpec(
            id="studio.archive_scan",
            title="Scan Studio Archive",
            description="Inspect video production packages, masters, and scratch directories.",
            category="studio",
            group="media",
            scope="repo",
            prominence="primary",
            mnemonic="a",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"studio_video"}),
            safety="read",
            handler=lambda ctx, _p, dry: _handle_studio_cmd(
                "studio.archive_scan", ["archive", "scan"], ctx, dry
            ),
        )
    )
    registry.register(
        ActionSpec(
            id="studio.broadcast_status",
            title="Studio Broadcast Status",
            description="Inspect YouTube broadcast metadata and publish status for video packages.",
            category="studio",
            group="media",
            scope="repo",
            prominence="secondary",
            mnemonic="b",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"studio_video"}),
            safety="read",
            handler=lambda ctx, _p, dry: _handle_studio_cmd(
                "studio.broadcast_status", ["broadcast", "status"], ctx, dry
            ),
        )
    )
    registry.register(
        ActionSpec(
            id="dev.pytest",
            title="Run Pytest Suite",
            description="Execute repository pytest tests inside the offline Python 3.13 uv sandbox.",
            category="code",
            group="code",
            scope="repo",
            prominence="primary",
            mnemonic="t",
            key="t",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"has_tests"}),
            safety="read",
            input_schema={
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "Optional specific test path."},
                },
            },
            handler=_handle_dev_pytest,
        )
    )
    registry.register(
        ActionSpec(
            id="dev.ruff",
            title="Run Ruff Lint Check",
            description="Run ruff static analysis over src/ and tests/.",
            category="code",
            group="code",
            scope="repo",
            prominence="primary",
            mnemonic="r",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"python_pkg"}),
            safety="read",
            input_schema={
                "type": "object",
                "properties": {
                    "fix": {"type": "boolean", "default": False, "description": "Apply safe auto-fixes."},
                },
            },
            handler=_handle_dev_ruff,
        )
    )
    registry.register(
        ActionSpec(
            id="media.svg.render",
            title="Render Custom-CSS SVG to PNG (svxiv)",
            description="Render pixel-exact PNG proof of an SVG with custom CSS & theme via svxiv --render.",
            category="media",
            group="media",
            scope="file",
            prominence="secondary",
            mnemonic="r",
            levels=frozenset({"filesystem", "repo", "subtree", "file"}),
            safety="write",
            input_schema={
                "type": "object",
                "properties": {
                    "svg_path": {"type": "string", "description": "Source SVG path (defaults to path)."},
                    "output": {"type": "string", "description": "Destination PNG file path."},
                    "theme": {
                        "type": "string",
                        "enum": ["dark", "light", "parchment", "print", "checker"],
                        "default": "dark",
                    },
                    "profile": {
                        "type": "string",
                        "enum": ["auto", "publish", "explorer", "medallion", "raw"],
                        "default": "auto",
                    },
                    "width": {"type": "integer", "default": 1200},
                    "height": {"type": "integer", "default": 0},
                    "css": {"type": "array", "description": "Optional list of custom CSS file paths."},
                },
                "required": ["output"],
            },
            handler=_handle_media_svg_render,
        )
    )
    registry.register(
        ActionSpec(
            id="media.images.view",
            title="Browse Images & SVGs in svxiv",
            description="Recursively aggregate images/SVGs under this node and launch svxiv grid.",
            category="media",
            group="media",
            scope="repo",
            prominence="palette_only",
            mnemonic="v",
            key="I",
            levels=frozenset({"filesystem", "org", "repo", "subtree", "file"}),
            safety="interactive",
            input_schema={
                "type": "object",
                "properties": {
                    "preset": {
                        "type": "string",
                        "enum": list(MEDIA_PRESETS),
                        "default": "all",
                    },
                    "select": {"type": "boolean", "default": False},
                },
            },
            handler=_handle_media_images_view,
        )
    )
    registry.register(
        ActionSpec(
            id="open.default",
            title="Open With Configured Opener",
            description="Launch the matching application from openers.toml for this file.",
            category="open",
            group="system",
            scope="file",
            prominence="palette_only",
            mnemonic="o",
            key="o",
            levels=frozenset({"file"}),
            safety="interactive",
            handler=_handle_open_default,
        )
    )
    registry.register(
        ActionSpec(
            id="publish.site",
            title="Open Built Website (clerkd)",
            description="Serve docs/ directly from clerkd (/site/<org>/<repo>/) in a photon-app window or browser.",
            category="docs",
            group="docs",
            scope="repo",
            prominence="palette_only",
            mnemonic="w",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"has_site"}),
            safety="interactive",
            input_schema={
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "enum": ["app", "browser", "url"],
                        "default": "app",
                    },
                    "subpath": {"type": "string", "default": ""},
                },
            },
            handler=_handle_publish_site,
        )
    )
    registry.register(
        ActionSpec(
            id="publish.serve",
            title="Serve Docs on Dedicated Port (publish serve)",
            description="Launch standalone publish serve HTTP server on port 8000+ and open Chrome.",
            category="docs",
            group="docs",
            scope="repo",
            prominence="secondary",
            mnemonic="p",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"sphinx_docs"}),
            safety="interactive",
            input_schema={
                "type": "object",
                "properties": {
                    "port": {"type": "integer", "default": 8000},
                    "build": {"type": "boolean", "default": False, "description": "Build before serving."},
                },
            },
            handler=_handle_publish_serve,
        )
    )
    registry.register(
        ActionSpec(
            id="publish.folio",
            title="Open Folio Review Viewer",
            description="Start (or reuse) the publish folio review server for this codex and open it in photon-app or browser.",
            category="docs",
            group="docs",
            scope="repo",
            prominence="palette_only",
            mnemonic="v",
            levels=_ALL_PROJECT_LEVELS,
            requires=frozenset({"folio_scans"}),
            safety="interactive",
            input_schema={
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "enum": ["app", "browser", "server"],
                        "default": "app",
                    },
                    "port": {"type": "integer"},
                },
            },
            handler=_handle_publish_folio_ui,
        )
    )
    registry.register(
        ActionSpec(
            id="clerk.doctor",
            title="Run Workspace & Service Doctor",
            description="Audit Python toolchain, managed web services, agent symlinks, Press manifest, and fleet health.",
            category="clerk",
            group="system",
            scope="workspace",
            prominence="secondary",
            mnemonic="d",
            levels=frozenset({"workspace", "org", "repo", "subtree", "file", "filesystem"}),
            safety="read",
            handler=_handle_clerk_doctor,
        )
    )
    registry.register(
        ActionSpec(
            id="open.editor",
            title="Edit in Neovim",
            description="Open the current file or directory in the configured editor.",
            category="open",
            group="system",
            scope="file",
            prominence="palette_only",
            mnemonic="e",
            key="e",
            levels=frozenset({"filesystem", "repo", "subtree", "file"}),
            safety="interactive",
            handler=_handle_open_editor,
        )
    )
