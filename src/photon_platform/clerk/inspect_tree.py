"""Structured AST & Sphinx/Codex tree analyzers for ``src/`` and ``docsrc/`` navigation."""

from __future__ import annotations

import ast
import json
import os
import re
import time
import tomllib
from pathlib import Path
from typing import Any

from .config import DEFAULT_IGNORE_DIRS

__all__ = [
    "inspect_docsrc_tree",
    "inspect_repo_subtrees",
    "inspect_resources_tree",
    "inspect_src_tree",
]

_RST_FIELD_RE = re.compile(r"^:([A-Za-z0-9_-]+):\s*(.*)$")
_RST_DIRECTIVE_RE = re.compile(r"^\.\.\s+([A-Za-z0-9_-]+)::\s*(.*)$")
_RST_IMAGE_RE = re.compile(r"^\s*\.\.\s+(?:image|figure)::\s+(\S+)", re.MULTILINE)
_RST_DOC_REF_RE = re.compile(r":doc:`(?:[^<`]*<)?([^>`]+)>?`")
_UNDERLINE_CHARS = frozenset("=-~^\"`#*+._")
_SVG_EXTS = frozenset({".svg", ".svgz"})
_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif"})


def _read_pyproject_scripts(repo_root: Path) -> list[dict[str, str]]:
    pyproject = repo_root / "pyproject.toml"
    if not pyproject.is_file():
        return []
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, tomllib.TOMLDecodeError):
        return []
    scripts = data.get("project", {}).get("scripts", {})
    if not isinstance(scripts, dict):
        return []
    return [{"name": str(k), "target": str(v)} for k, v in sorted(scripts.items())]


def _unwrap_namespace_dir(src_dir: Path) -> tuple[Path, list[str]]:
    """Unwrap single-child namespace wrapper directories inside ``src/``.

    For example ``src/photon_platform/clerk/`` has empty wrapper folders
    ``photon_platform`` containing only ``clerk``; unwrapping returns
    ``(src/photon_platform/clerk, ["photon_platform", "clerk"])`` while keeping
    the real filesystem path intact.
    """
    cur = src_dir
    prefix_parts: list[str] = []
    for _ in range(3):
        try:
            children = [
                e
                for e in os.scandir(cur)
                if not e.name.startswith(".")
                and e.name not in DEFAULT_IGNORE_DIRS
                and e.name != "__pycache__"
                and not e.name.endswith(".egg-info")
            ]
        except OSError:
            break
        dirs = [e for e in children if e.is_dir(follow_symlinks=False)]
        files = [e for e in children if e.is_file(follow_symlinks=False)]
        # Stop if there are real source files (other than an empty namespace __init__.py)
        real_files = [f for f in files if f.name != "__init__.py"]
        if len(dirs) == 1 and not real_files:
            only_dir = Path(dirs[0].path)
            if (cur / "__init__.py").is_file() and (cur / "__init__.py").stat().st_size > 200:
                break
            prefix_parts.append(only_dir.name)
            cur = only_dir
        else:
            break
    return cur, prefix_parts


def _parse_python_module(py_path: Path, rel_path: str, dotted_name: str) -> dict[str, Any]:
    """Extract docstring, AST classes/functions, imports, and line count from a ``.py`` file."""
    try:
        source = py_path.read_text(encoding="utf-8", errors="replace")
        size_bytes = py_path.stat().st_size
    except OSError:
        source = ""
        size_bytes = 0

    lines = source.splitlines()
    line_count = len(lines)
    doc_first = ""
    symbols: list[dict[str, Any]] = []
    imports_local: list[str] = []
    imports_external: list[str] = []

    try:
        tree = ast.parse(source)
        doc = ast.get_docstring(tree) or ""
        if doc:
            doc_first = doc.strip().splitlines()[0].strip()[:140]

        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                methods = [
                    {
                        "name": m.name,
                        "line": m.lineno,
                        "async": isinstance(m, ast.AsyncFunctionDef),
                        "private": m.name.startswith("_"),
                    }
                    for m in node.body
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                cls_doc = (ast.get_docstring(node) or "").strip().splitlines()
                symbols.append(
                    {
                        "kind": "class",
                        "name": node.name,
                        "line": node.lineno,
                        "doc": cls_doc[0][:100] if cls_doc else "",
                        "methods": methods,
                        "method_count": len(methods),
                        "private": node.name.startswith("_"),
                    }
                )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_doc = (ast.get_docstring(node) or "").strip().splitlines()
                symbols.append(
                    {
                        "kind": "function",
                        "name": node.name,
                        "line": node.lineno,
                        "async": isinstance(node, ast.AsyncFunctionDef),
                        "doc": fn_doc[0][:100] if fn_doc else "",
                        "private": node.name.startswith("_"),
                    }
                )
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top not in imports_external:
                        imports_external.append(top)
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    mod = "." * node.level + (node.module or "")
                    if mod not in imports_local:
                        imports_local.append(mod)
                elif node.module:
                    top = node.module.split(".")[0]
                    if top not in imports_external:
                        imports_external.append(top)
    except SyntaxError:
        pass

    class_count = sum(1 for s in symbols if s["kind"] == "class")
    func_count = sum(1 for s in symbols if s["kind"] == "function")
    return {
        "name": py_path.name,
        "path": str(py_path),
        "rel_path": rel_path,
        "dotted": dotted_name,
        "size_bytes": size_bytes,
        "lines": line_count,
        "doc": doc_first,
        "class_count": class_count,
        "func_count": func_count,
        "symbols": symbols,
        "imports_local": imports_local[:12],
        "imports_external": imports_external[:16],
        "file_kind": "python",
    }


def inspect_src_tree(
    target_path: Path | str,
    *,
    repo_root: Path | None = None,
    max_modules: int = 350,
) -> dict[str, Any]:
    """Analyze a repository's ``src/`` subtree into packages, modules, and global AST symbols."""
    t0 = time.monotonic()
    resolved = Path(target_path).expanduser().resolve()
    root = repo_root.resolve() if repo_root else resolved.parent

    # Unwrap single-child namespace wrappers when browsing top-level `src/`
    effective_root = resolved
    namespace_parts: list[str] = []
    if resolved.name == "src" or (
        repo_root is not None
        and resolved.is_relative_to(repo_root / "src")
        and len(resolved.relative_to(repo_root / "src").parts) <= 1
    ):
        effective_root, namespace_parts = _unwrap_namespace_dir(resolved)

    src_base = (root / "src") if (root / "src").is_dir() else resolved
    try:
        pkg_rel_parts = list(effective_root.relative_to(src_base).parts)
    except ValueError:
        pkg_rel_parts = namespace_parts
    package_dotted = ".".join(pkg_rel_parts) if pkg_rel_parts else effective_root.name

    packages: dict[str, dict[str, Any]] = {}
    modules: list[dict[str, Any]] = []
    all_symbols: list[dict[str, Any]] = []
    other_assets: list[dict[str, Any]] = []

    def _ensure_pkg(rel_dir: str, dir_path: Path) -> dict[str, Any]:
        if rel_dir not in packages:
            dotted = (
                package_dotted
                if not rel_dir
                else f"{package_dotted}.{rel_dir.replace('/', '.')}"
                if package_dotted
                else rel_dir.replace("/", ".")
            )
            packages[rel_dir] = {
                "rel_dir": rel_dir,
                "name": dir_path.name,
                "path": str(dir_path),
                "dotted": dotted,
                "doc": "",
                "modules": [],
                "asset_count": 0,
                "total_lines": 0,
            }
        return packages[rel_dir]

    _ensure_pkg("", effective_root)

    for dirpath_str, dirnames, filenames in os.walk(effective_root):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if not d.startswith(".")
            and d not in DEFAULT_IGNORE_DIRS
            and d != "__pycache__"
            and not d.endswith(".egg-info")
        )
        dirpath = Path(dirpath_str)
        try:
            rel_dir_path = dirpath.relative_to(effective_root)
            rel_dir = "" if str(rel_dir_path) == "." else rel_dir_path.as_posix()
        except ValueError:
            rel_dir = ""

        pkg = _ensure_pkg(rel_dir, dirpath)
        for fname in sorted(filenames):
            if fname.startswith(".") or fname.endswith((".pyc", ".pyo")):
                continue
            fpath = dirpath / fname
            rel_file = f"{rel_dir}/{fname}" if rel_dir else fname
            if fpath.suffix.lower() in {".py", ".pyi"}:
                if len(modules) >= max_modules:
                    continue
                stem = fpath.stem
                mod_dotted = (
                    pkg["dotted"]
                    if stem == "__init__"
                    else f"{pkg['dotted']}.{stem}"
                    if pkg["dotted"]
                    else stem
                )
                mod = _parse_python_module(fpath, rel_file, mod_dotted)
                if stem == "__init__" and mod["doc"] and not pkg["doc"]:
                    pkg["doc"] = mod["doc"]
                pkg["modules"].append(mod)
                pkg["total_lines"] += mod["lines"]
                modules.append(mod)
                for sym in mod["symbols"]:
                    all_symbols.append(
                        {
                            "kind": sym["kind"],
                            "name": sym["name"],
                            "line": sym["line"],
                            "doc": sym["doc"],
                            "private": sym["private"],
                            "module": mod_dotted,
                            "rel_path": rel_file,
                            "path": str(fpath),
                        }
                    )
            else:
                pkg["asset_count"] += 1
                if len(other_assets) < 80:
                    try:
                        sz = fpath.stat().st_size
                    except OSError:
                        sz = 0
                    other_assets.append(
                        {
                            "name": fname,
                            "path": str(fpath),
                            "rel_path": rel_file,
                            "size_bytes": sz,
                        }
                    )

    # Sort packages: root package first, then alphabetical by rel_dir
    ordered_pkgs = sorted(packages.values(), key=lambda p: (p["rel_dir"] != "", p["rel_dir"]))
    # Remove empty non-root asset-only folders only if totally empty
    ordered_pkgs = [p for p in ordered_pkgs if p["modules"] or p["asset_count"] or p["rel_dir"] == ""]

    # Companion tests directory summary
    tests_dir = root / "tests"
    test_files: list[dict[str, Any]] = []
    if tests_dir.is_dir():
        for tf in sorted(tests_dir.rglob("test_*.py"))[:60]:
            test_files.append(
                {
                    "name": tf.name,
                    "rel_path": tf.relative_to(tests_dir).as_posix(),
                    "path": str(tf),
                }
            )

    # Pick a sensible default module to pre-open in the inspector
    default_module = None
    for candidate_name in ("__main__.py", "app.py", "cli.py", "core.py", "__init__.py"):
        hit = next((m for m in modules if m["name"] == candidate_name and m["lines"] > 5), None)
        if hit:
            default_module = hit["path"]
            break
    if default_module is None and modules:
        default_module = max(modules, key=lambda m: m["lines"])["path"]

    return {
        "kind": "src_tree",
        "path": str(resolved),
        "effective_root": str(effective_root),
        "unwrapped": effective_root != resolved,
        "repo_root": str(root),
        "package_dotted": package_dotted,
        "scripts": _read_pyproject_scripts(root),
        "totals": {
            "packages": len(ordered_pkgs),
            "modules": len(modules),
            "lines": sum(m["lines"] for m in modules),
            "classes": sum(m["class_count"] for m in modules),
            "functions": sum(m["func_count"] for m in modules),
            "assets": len(other_assets),
            "tests": len(test_files),
        },
        "packages": ordered_pkgs,
        "symbols": sorted(all_symbols, key=lambda s: (s["private"], s["name"].casefold())),
        "assets": other_assets,
        "tests_dir": str(tests_dir) if tests_dir.is_dir() else None,
        "test_files": test_files,
        "default_file": default_module,
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
    }


def _parse_doc_page(doc_path: Path, rel_path: str, docsrc_root: Path, docs_out: Path | None) -> dict[str, Any]:
    """Parse an RST or Markdown page for title, Sphinx metadata, headings, toctree refs, and images."""
    try:
        text = doc_path.read_text(encoding="utf-8", errors="replace")
        st = doc_path.stat()
    except OSError:
        text = ""
        st = None

    lines = text.splitlines()
    ext = doc_path.suffix.lower()
    meta: dict[str, str] = {}
    headings: list[dict[str, Any]] = []
    toctree_refs: list[str] = []
    image_refs: list[str] = []
    summary = ""

    if ext == ".md":
        for idx, raw in enumerate(lines, start=1):
            stripped = raw.strip()
            if stripped.startswith("#"):
                headings.append({"text": stripped.lstrip("#").strip(), "line": idx})
            elif not summary and stripped and not stripped.startswith(("![", "---", "```", "<!--")):
                summary = stripped[:140]
    else:
        # 1. Leading Sphinx field list metadata
        for raw in lines[:30]:
            stripped = raw.strip()
            if not stripped:
                continue
            m = _RST_FIELD_RE.match(stripped)
            if m:
                meta[m.group(1).strip()] = m.group(2).strip()
            elif not stripped.startswith(".."):
                break

        # 2. Headings (supports both overline+underline and underline-only RST titles)
        i = 0
        while i < len(lines) - 1:
            cur = lines[i].strip()
            nxt = lines[i + 1].strip()
            if (
                cur
                and nxt
                and len(nxt) >= max(3, len(cur) - 2)
                and len(set(nxt)) == 1
                and nxt[0] in _UNDERLINE_CHARS
                and not cur.startswith(("..", ":", "|"))
                and not (len(set(cur)) == 1 and cur[0] in _UNDERLINE_CHARS)
            ):
                headings.append({"text": cur, "line": i + 1})
                i += 2
                continue
            i += 1

        # 3. Extract active (non-commented) .. toctree:: entries and :doc: refs
        in_toctree = False
        toctree_indent = 0
        for raw in lines:
            stripped = raw.strip()
            indent = len(raw) - len(raw.lstrip(" "))
            if in_toctree:
                if not stripped:
                    continue
                if indent <= toctree_indent:
                    in_toctree = False
                elif not stripped.startswith(":"):
                    # Handle `Label <target>` syntax
                    m_ang = re.search(r"<([^>]+)>", stripped)
                    ref = (m_ang.group(1) if m_ang else stripped).strip()
                    if ref and ref not in toctree_refs:
                        toctree_refs.append(ref)
                    continue
            if stripped.startswith(".. toctree::"):
                in_toctree = True
                toctree_indent = indent

        # Also extract :doc:`...` targets as secondary reading-order hints
        for ref in _RST_DOC_REF_RE.findall(text):
            cleaned = ref.strip().lstrip("/")
            if cleaned and cleaned not in toctree_refs:
                toctree_refs.append(cleaned)

        # 4. Referenced images/SVGs
        for img_rel in _RST_IMAGE_RE.findall(text):
            candidate = (doc_path.parent / img_rel).resolve()
            if candidate.is_file():
                image_refs.append(str(candidate))

        # 5. Summary excerpt (first prose line after title/metadata)
        skip_block = False
        for raw in lines:
            stripped = raw.strip()
            if not stripped:
                skip_block = False
                continue
            if stripped.startswith(("..", ":")) or (
                len(set(stripped)) == 1 and stripped[0] in _UNDERLINE_CHARS
            ):
                skip_block = True
                continue
            if skip_block and raw.startswith("   "):
                continue
            if headings and stripped == headings[0]["text"]:
                continue
            summary = re.sub(r":[a-zA-Z0-9_-]+:`([^`<]+?)(?:\s*<[^>]+>)?`", r"\1", stripped)[:140]
            break

    title = (
        meta.get("book_title")
        or meta.get("site_title")
        or (headings[0]["text"] if headings else doc_path.stem.replace("_", " ").replace("-", " "))
    )

    # Check paired built HTML output in docs/
    built_html: str | None = None
    built_rel: str | None = None
    if docs_out is not None and docs_out.is_dir():
        try:
            rel_from_docsrc = doc_path.relative_to(docsrc_root).with_suffix(".html")
            html_candidate = docs_out / rel_from_docsrc
            if html_candidate.is_file():
                built_html = str(html_candidate)
                built_rel = rel_from_docsrc.as_posix()
        except ValueError:
            pass

    return {
        "name": doc_path.name,
        "path": str(doc_path),
        "rel_path": rel_path,
        "title": title,
        "summary": summary,
        "ext": ext,
        "lines": len(lines),
        "size_bytes": st.st_size if st else 0,
        "mtime": st.st_mtime if st else 0.0,
        "meta": meta,
        "layout": meta.get("layout", ""),
        "order": meta.get("order", ""),
        "status": meta.get("status", ""),
        "headings": headings[:24],
        "heading_count": len(headings),
        "toctree_refs": toctree_refs[:40],
        "image_refs": image_refs[:12],
        "built_html": built_html,
        "built_rel": built_rel,
        "is_index": doc_path.name in {"index.rst", "index.md"},
        "is_folio": bool(re.match(r"^\d{3,4}\.rst$", doc_path.name)),
    }


def inspect_docsrc_tree(
    target_path: Path | str,
    *,
    repo_root: Path | None = None,
    max_pages: int = 300,
) -> dict[str, Any]:
    """Analyze a ``docsrc/`` subtree into titled sections, pages, reading order, and plates."""
    t0 = time.monotonic()
    resolved = Path(target_path).expanduser().resolve()
    root = repo_root.resolve() if repo_root else resolved.parent
    docsrc_root = (root / "docsrc") if (root / "docsrc").is_dir() else resolved
    docs_out = (root / "docs") if (root / "docs").is_dir() else None

    # Parse current directory's index page first for reading order + title
    index_page: dict[str, Any] | None = None
    for idx_name in ("index.rst", "index.md"):
        cand = resolved / idx_name
        if cand.is_file():
            index_page = _parse_doc_page(cand, idx_name, docsrc_root, docs_out)
            break

    order_map: dict[str, int] = {}
    if index_page:
        for pos, ref in enumerate(index_page["toctree_refs"]):
            base_ref = ref.removesuffix(".rst").removesuffix(".md")
            first_seg = base_ref.split("/")[0]
            order_map.setdefault(base_ref, pos)
            order_map.setdefault(first_seg, pos)

    sections: list[dict[str, Any]] = []
    direct_pages: list[dict[str, Any]] = []
    plates: list[dict[str, Any]] = []
    direct_svgs = 0

    # Direct children scan (fast even for massive codices like Euclid!)
    try:
        entries = sorted(os.scandir(resolved), key=lambda e: e.name.casefold())
    except OSError:
        entries = []

    for entry in entries:
        if entry.name.startswith(".") or entry.name in {"__pycache__", "_build"}:
            continue
        epath = Path(entry.path)
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
        except OSError:
            continue

        if is_dir:
            if entry.name.startswith("_"):
                # Still count static SVGs inside _static
                if entry.name == "_static":
                    for svg in sorted(epath.rglob("*.svg")):
                        direct_svgs += 1
                        if len(plates) < 120:
                            plates.append(
                                {
                                    "name": svg.name,
                                    "rel_path": svg.relative_to(resolved).as_posix(),
                                    "path": str(svg),
                                    "kind": "svg",
                                }
                            )
                continue

            sub_idx = None
            for idx_name in ("index.rst", "index.md"):
                if (epath / idx_name).is_file():
                    sub_idx = _parse_doc_page(
                        epath / idx_name,
                        f"{entry.name}/{idx_name}",
                        docsrc_root,
                        docs_out,
                    )
                    break

            # Quick recursive count of RST/MD pages & SVGs/images under this section
            rst_cnt = 0
            svg_cnt = 0
            img_cnt = 0
            child_preview: list[dict[str, Any]] = []
            for dp_str, dnames, fnames in os.walk(epath):
                dnames[:] = sorted(
                    d for d in dnames if not d.startswith((".", "_")) and d != "__pycache__"
                )
                dp = Path(dp_str)
                for fn in sorted(fnames):
                    ext = Path(fn).suffix.lower()
                    if ext in {".rst", ".md"}:
                        rst_cnt += 1
                        if len(child_preview) < 8 and dp == epath and fn not in {"index.rst", "index.md"}:
                            fp = dp / fn
                            child_preview.append(
                                {
                                    "name": fn,
                                    "path": str(fp),
                                    "rel_path": fp.relative_to(resolved).as_posix(),
                                    "title": _parse_doc_page(
                                        fp, fp.relative_to(resolved).as_posix(), docsrc_root, docs_out
                                    )["title"],
                                }
                            )
                    elif ext in _SVG_EXTS:
                        svg_cnt += 1
                        if len(plates) < 120:
                            fp = dp / fn
                            plates.append(
                                {
                                    "name": fn,
                                    "rel_path": fp.relative_to(resolved).as_posix(),
                                    "path": str(fp),
                                    "kind": "svg",
                                }
                            )
                    elif ext in _IMAGE_EXTS:
                        img_cnt += 1

            sec_title = (
                sub_idx["title"]
                if sub_idx
                else entry.name.replace("_", " ").replace("-", " ").title()
            )
            sections.append(
                {
                    "name": entry.name,
                    "path": str(epath),
                    "title": sec_title,
                    "summary": sub_idx["summary"] if sub_idx else "",
                    "layout": sub_idx["layout"] if sub_idx else "",
                    "index_path": sub_idx["path"] if sub_idx else None,
                    "page_count": rst_cnt,
                    "svg_count": svg_cnt,
                    "image_count": img_cnt,
                    "toc_rank": order_map.get(entry.name, 9999),
                    "child_pages": child_preview,
                }
            )
        else:
            ext = epath.suffix.lower()
            if ext in {".rst", ".md"} and len(direct_pages) < max_pages:
                pg = _parse_doc_page(epath, entry.name, docsrc_root, docs_out)
                pg["toc_rank"] = 0 if pg["is_index"] else order_map.get(epath.stem, 9999)
                direct_pages.append(pg)
            elif ext in _SVG_EXTS:
                direct_svgs += 1
                if len(plates) < 120:
                    plates.append(
                        {
                            "name": entry.name,
                            "rel_path": entry.name,
                            "path": str(epath),
                            "kind": "svg",
                        }
                    )

    sections.sort(key=lambda s: (s["toc_rank"], s["name"].casefold()))
    direct_pages.sort(key=lambda p: (not p["is_index"], p["toc_rank"], p["name"].casefold()))

    # Built docs status & root URL
    built_index = docs_out / "index.html" if docs_out else None
    docs_status = "none"
    if docs_out and built_index and built_index.is_file():
        src_latest = max((p["mtime"] for p in direct_pages), default=0.0)
        built_mtime = built_index.stat().st_mtime
        for marker in (".buildinfo", "objects.inv", "searchindex.js"):
            mp = docs_out / marker
            if mp.is_file():
                try:
                    built_mtime = max(built_mtime, mp.stat().st_mtime)
                except OSError:
                    pass
        docs_status = "stale" if src_latest > built_mtime + 2.0 else "fresh"
    elif (docsrc_root / "conf.py").is_file():
        docs_status = "missing"

    # Relative section breadcrumb within docsrc
    try:
        rel_sub = resolved.relative_to(docsrc_root).as_posix()
        if rel_sub == ".":
            rel_sub = ""
    except ValueError:
        rel_sub = ""

    default_file = (
        index_page["path"]
        if index_page
        else (direct_pages[0]["path"] if direct_pages else None)
    )

    total_pages = len(direct_pages) + sum(s["page_count"] for s in sections)
    total_svgs = direct_svgs + sum(s["svg_count"] for s in sections)
    total_imgs = sum(s["image_count"] for s in sections) + sum(
        1 for e in entries if e.is_file(follow_symlinks=False) and Path(e.name).suffix.lower() in _IMAGE_EXTS
    )

    return {
        "kind": "docsrc_tree",
        "path": str(resolved),
        "docsrc_root": str(docsrc_root),
        "repo_root": str(root),
        "rel_subpath": rel_sub,
        "title": index_page["title"] if index_page else (resolved.name or "docsrc"),
        "summary": index_page["summary"] if index_page else "",
        "layout": index_page["layout"] if index_page else "",
        "docs_status": docs_status,
        "built_index": str(built_index) if built_index and built_index.is_file() else None,
        "totals": {
            "sections": len(sections),
            "direct_pages": len(direct_pages),
            "total_pages": total_pages,
            "svgs": total_svgs,
            "images": total_imgs,
        },
        "sections": sections,
        "pages": direct_pages,
        "plates": plates[:80],
        "default_file": default_file,
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
    }


_FOLIO_DIR_RE = re.compile(r"^\d{3,5}$")


def _read_json_safe(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        obj = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return obj if isinstance(obj, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def inspect_resources_tree(
    target_path: Path | str,
    repo_root: Path | str | None = None,
    *,
    max_folios: int = 800,
) -> dict[str, Any]:
    """Analyze a repository's ``resources/`` archival/codex tree (editions, folios, scans, RST, SVGs)."""
    t0 = time.monotonic()
    resolved = Path(target_path).expanduser().resolve()
    if resolved.is_file():
        resolved = resolved.parent

    root = Path(repo_root).expanduser().resolve() if repo_root else resolved
    resources_root = resolved
    if repo_root:
        cand = root / "resources"
        if cand.is_dir() and (resolved == cand or resolved.is_relative_to(cand)):
            resources_root = cand
    elif resolved.name != "resources":
        for p in resolved.parents:
            if p.name == "resources":
                resources_root = p
                root = p.parent
                break

    docsrc_root = root / "docsrc" if (root / "docsrc").is_dir() else None

    try:
        rel_sub = resolved.relative_to(resources_root).as_posix()
        if rel_sub == ".":
            rel_sub = ""
    except ValueError:
        rel_sub = ""

    review_map = _read_json_safe(resolved / "review_status.json")
    if not review_map and resolved != resources_root:
        review_map = _read_json_safe(resources_root / "review_status.json")
    folio_map = _read_json_safe(resolved / "folio_map.json")
    if not folio_map and resolved != resources_root:
        folio_map = _read_json_safe(resources_root / "folio_map.json")

    editions: list[dict[str, Any]] = []
    folios: list[dict[str, Any]] = []
    assets: list[dict[str, Any]] = []

    def _scan_folio_dir(fdir: Path, edition_name: str) -> dict[str, Any]:
        fid = fdir.name
        scan_path: str | None = None
        rst_path: str | None = None
        svg_paths: list[str] = []
        try:
            for item in sorted(os.scandir(fdir), key=lambda e: e.name.casefold()):
                if item.name.startswith(".") or not item.is_file(follow_symlinks=True):
                    continue
                fp = Path(item.path)
                ext = fp.suffix.lower()
                if ext in _IMAGE_EXTS and scan_path is None:
                    scan_path = str(fp)
                elif ext in {".rst", ".md"} and rst_path is None:
                    rst_path = str(fp)
                elif ext in _SVG_EXTS:
                    svg_paths.append(str(fp))
        except OSError:
            pass

        # Mirror check in docsrc/ for transcribed RST and calibrated SVGs
        if docsrc_root is not None:
            mirror_candidates = [docsrc_root / edition_name / fid, docsrc_root / fid] if edition_name else [docsrc_root / fid]
            for mdir in mirror_candidates:
                if not mdir.is_dir():
                    continue
                if rst_path is None:
                    for cand_rst in (mdir / "index.rst", mdir / f"{fid}.rst"):
                        if cand_rst.is_file():
                            rst_path = str(cand_rst)
                            break
                if not svg_paths:
                    svg_paths = [
                        str(p)
                        for p in sorted(mdir.iterdir(), key=lambda x: x.name.casefold())
                        if p.is_file() and p.suffix.lower() in _SVG_EXTS
                    ]
                break

        raw_status = review_map.get(fid)
        if isinstance(raw_status, dict):
            status = str(raw_status.get("status") or "")
        elif isinstance(raw_status, str):
            status = raw_status
        else:
            status = ""
        if not status:
            if scan_path and rst_path and svg_paths:
                status = "complete"
            elif scan_path and rst_path:
                status = "transcribed"
            elif scan_path:
                status = "scanned"
            elif rst_path or svg_paths:
                status = "partial"
            else:
                status = "empty"

        primary = svg_paths[0] if svg_paths else (scan_path or rst_path)
        return {
            "id": fid,
            "edition": edition_name,
            "dir_path": str(fdir),
            "scan_path": scan_path,
            "has_scan": bool(scan_path),
            "rst_path": rst_path,
            "has_rst": bool(rst_path),
            "svg_paths": svg_paths[:20],
            "svg_count": len(svg_paths),
            "status": status,
            "primary_path": primary,
        }

    try:
        top_entries = sorted(
            (e for e in os.scandir(resolved) if not e.name.startswith(".") and e.name not in DEFAULT_IGNORE_DIRS),
            key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.casefold()),
        )
    except OSError:
        top_entries = []

    for entry in top_entries:
        epath = Path(entry.path)
        if entry.is_dir(follow_symlinks=False):
            if _FOLIO_DIR_RE.match(entry.name):
                if len(folios) < max_folios:
                    folios.append(_scan_folio_dir(epath, rel_sub))
                continue

            # Inspect child directory as an edition / volume folder
            sub_folios = 0
            sub_scans = 0
            sub_svgs = 0
            has_fmap = (epath / "folio_map.json").is_file()
            try:
                for ch in sorted(os.scandir(epath), key=lambda e: e.name.casefold()):
                    if ch.name.startswith("."):
                        continue
                    cp = Path(ch.path)
                    if ch.is_dir(follow_symlinks=False) and _FOLIO_DIR_RE.match(ch.name):
                        sub_folios += 1
                        if len(folios) < max_folios:
                            frec = _scan_folio_dir(cp, entry.name)
                            folios.append(frec)
                            if frec["has_scan"]:
                                sub_scans += 1
                            sub_svgs += frec["svg_count"]
                    elif ch.is_file(follow_symlinks=True):
                        ext = cp.suffix.lower()
                        if ext in _IMAGE_EXTS:
                            sub_scans += 1
                        elif ext in _SVG_EXTS:
                            sub_svgs += 1
            except OSError:
                pass

            editions.append(
                {
                    "name": entry.name,
                    "path": str(epath),
                    "folio_count": sub_folios,
                    "scan_count": sub_scans,
                    "svg_count": sub_svgs,
                    "has_folio_map": has_fmap,
                }
            )
        else:
            ext = epath.suffix.lower()
            try:
                sz = entry.stat().st_size
            except OSError:
                sz = 0
            assets.append(
                {
                    "name": entry.name,
                    "path": str(epath),
                    "ext": ext,
                    "size_bytes": sz,
                    "kind": "svg" if ext in _SVG_EXTS else ("image" if ext in _IMAGE_EXTS else "file"),
                }
            )

    # Also treat loose numbered scan images inside an edition folder (e.g., 0001.png) as virtual folios
    if not folios:
        for asset in assets:
            stem = Path(asset["name"]).stem
            if asset["kind"] == "image" and (_FOLIO_DIR_RE.match(stem) or "folio" in stem.lower()):
                folios.append(
                    {
                        "id": stem,
                        "edition": rel_sub,
                        "dir_path": str(resolved),
                        "scan_path": asset["path"],
                        "has_scan": True,
                        "rst_path": None,
                        "has_rst": False,
                        "svg_paths": [],
                        "svg_count": 0,
                        "status": "scanned",
                        "primary_path": asset["path"],
                    }
                )

    default_file = (
        folios[0]["primary_path"]
        if folios and folios[0].get("primary_path")
        else (assets[0]["path"] if assets else None)
    )

    return {
        "kind": "resources_tree",
        "path": str(resolved),
        "resources_root": str(resources_root),
        "repo_root": str(root),
        "rel_subpath": rel_sub,
        "has_folio_map": bool(folio_map) or any(e["has_folio_map"] for e in editions),
        "totals": {
            "editions": len(editions),
            "folios": len(folios),
            "with_scan": sum(1 for f in folios if f["has_scan"]),
            "with_rst": sum(1 for f in folios if f["has_rst"]),
            "with_svg": sum(1 for f in folios if f["svg_count"] > 0),
            "assets": len(assets),
        },
        "editions": editions,
        "folios": folios,
        "assets": assets[:250],
        "default_file": default_file,
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
    }


def inspect_repo_subtrees(repo_root: Path) -> list[dict[str, Any]]:
    """Return crisp quick-navigation metadata for key subtrees inside ``repo_root``."""
    specs = [
        ("src", "Source Code", "python", "dashboard"),
        ("docsrc", "Docs & Codex", "rst", "dashboard"),
        ("tests", "Test Suite", "shell", "files"),
        ("docs", "Built Site", "html", "files"),
        ("resources", "Archival Resources", "image", "dashboard"),
        ("videos", "Video Studio", "studio", "files"),
        ("episodes", "Episodes Studio", "studio", "files"),
        ("demos", "Demos", "python", "files"),
        ("scripts", "Scripts", "shell", "files"),
    ]
    out: list[dict[str, Any]] = []
    for dirname, label, kind, target_mode in specs:
        sub = repo_root / dirname
        if not sub.is_dir():
            continue
        detail = ""
        nav_path = str(sub)
        if dirname == "src":
            eff, parts = _unwrap_namespace_dir(sub)
            py_cnt = sum(1 for _ in eff.rglob("*.py"))
            detail = f"{'.'.join(parts)} · {py_cnt} .py" if parts else f"{py_cnt} .py"
        elif dirname == "docsrc":
            rst_cnt = sum(1 for _ in sub.rglob("*.rst")) + sum(1 for _ in sub.rglob("*.md"))
            svg_cnt = sum(1 for _ in sub.rglob("*.svg"))
            detail = f"{rst_cnt} docs · {svg_cnt} SVGs" if svg_cnt else f"{rst_cnt} docs"
        elif dirname == "tests":
            t_cnt = sum(1 for _ in sub.rglob("test_*.py"))
            detail = f"{t_cnt} test files"
        elif dirname == "docs":
            detail = "index.html ready" if (sub / "index.html").is_file() else "output dir"
        elif dirname == "resources":
            try:
                entries = [e for e in os.scandir(sub) if not e.name.startswith(".")]
                dirs = [e for e in entries if e.is_dir(follow_symlinks=False)]
                detail = f"{len(dirs)} dirs · {len(entries)} items" if dirs else f"{len(entries)} items"
            except OSError:
                detail = ""
        else:
            try:
                cnt = sum(1 for e in os.scandir(sub) if not e.name.startswith("."))
                detail = f"{cnt} items"
            except OSError:
                detail = ""
        out.append(
            {
                "name": dirname,
                "label": label,
                "path": nav_path,
                "kind": kind,
                "mode": target_mode,
                "detail": detail,
            }
        )
    return out
