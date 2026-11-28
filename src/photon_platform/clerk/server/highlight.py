"""Server-side syntax highlighting for Clerk's file viewer via Pygments."""

from __future__ import annotations

import html
from pathlib import Path

from pygments.lexer import Lexer
from pygments.lexers import (
    TextLexer,
    get_lexer_by_name,
    get_lexer_for_filename,
    guess_lexer,
)
from pygments.token import STANDARD_TYPES, Token
from pygments.util import ClassNotFound

__all__ = ["highlight_source", "resolve_lexer"]

_EXACT_NAME_LEXERS: dict[str, str] = {
    "makefile": "make",
    "gnumakefile": "make",
    "dockerfile": "docker",
    "containerfile": "docker",
    "gemfile": "ruby",
    "justfile": "make",
    ".bashrc": "bash",
    ".bash_profile": "bash",
    ".bash_aliases": "bash",
    ".zshrc": "bash",
    ".profile": "bash",
    ".functions": "bash",
    ".aliases": "bash",
    ".exports": "bash",
    ".gitignore": "ini",
    ".gitattributes": "ini",
    ".gitmodules": "ini",
    ".editorconfig": "ini",
    ".env": "bash",
    ".env.example": "bash",
    "rifle.conf": "ini",
    "rc.conf": "ini",
    "flake8": "ini",
    "license": "text",
    "copying": "text",
}

_EXT_LEXERS: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".rst": "rst",
    ".md": "markdown",
    ".markdown": "markdown",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".jsonl": "json",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".css": "css",
    ".scss": "scss",
    ".html": "html",
    ".htm": "html",
    ".j2": "html+jinja",
    ".jinja": "html+jinja",
    ".jinja2": "html+jinja",
    ".xml": "xml",
    ".svg": "xml",
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    ".fish": "fish",
    ".ini": "ini",
    ".cfg": "ini",
    ".conf": "ini",
    ".service": "ini",
    ".timer": "ini",
    ".socket": "ini",
    ".desktop": "ini",
    ".rs": "rust",
    ".tex": "tex",
    ".bib": "bibtex",
    ".sql": "sql",
    ".diff": "diff",
    ".patch": "diff",
    ".csv": "text",
    ".tsv": "text",
    ".csml": "yaml",
    ".scr": "text",
    ".txt": "text",
    ".log": "text",
    ".lock": "toml",
}

_TOKEN_CLASS_CACHE: dict[object, str] = {}


def _token_css_class(ttype: object) -> str:
    """Resolve a Pygments token type to its short CSS suffix (e.g. ``'k'``, ``'nf'``)."""
    cached = _TOKEN_CLASS_CACHE.get(ttype)
    if cached is not None:
        return cached
    cur = ttype
    short = ""
    while cur is not None:
        val = STANDARD_TYPES.get(cur)
        if val:
            short = val
            break
        cur = getattr(cur, "parent", None)
    _TOKEN_CLASS_CACHE[ttype] = short
    return short


def resolve_lexer(filename: str, text: str = "") -> Lexer:
    """Pick the best Pygments lexer for ``filename`` and optional file content."""
    path = Path(filename)
    lower_name = path.name.lower()
    ext = path.suffix.lower()

    alias = _EXACT_NAME_LEXERS.get(lower_name) or _EXT_LEXERS.get(ext)
    if alias:
        try:
            return get_lexer_by_name(alias, stripnl=False)
        except ClassNotFound:
            pass

    try:
        return get_lexer_for_filename(path.name, text[:4096], stripnl=False)
    except ClassNotFound:
        pass

    if text.startswith("#!"):
        try:
            return guess_lexer(text[:4096], stripnl=False)
        except ClassNotFound:
            pass

    return TextLexer(stripnl=False)


def highlight_source(text: str, filename: str) -> tuple[str, str, int]:
    """Render ``text`` into line-numbered, syntax-highlighted HTML rows.

    Every token is HTML-escaped and split cleanly across newline boundaries so
    multi-line strings and comments keep balanced ``<span>`` tags on every row.

    Args:
        text: Source text to highlight.
        filename: Filename (or path) used for lexer detection.

    Returns:
        Tuple of ``(html_rows, lexer_display_name, line_count)``.
    """
    lexer = resolve_lexer(filename, text)
    lines: list[list[str]] = [[]]

    for ttype, value in lexer.get_tokens(text):
        if not value:
            continue
        cls = _token_css_class(ttype)
        # Skip wrapping plain whitespace/text tokens to keep DOM compact
        wrap = bool(cls) and ttype not in (Token.Text, Token.Text.Whitespace)
        parts = value.split("\n")
        for idx, chunk in enumerate(parts):
            if idx > 0:
                lines.append([])
            if not chunk:
                continue
            escaped = html.escape(chunk, quote=False)
            if wrap:
                lines[-1].append(f'<span class="hl-{cls}">{escaped}</span>')
            else:
                lines[-1].append(escaped)

    # Drop a trailing empty line created solely by a final newline
    if len(lines) > 1 and not lines[-1]:
        lines.pop()

    rows: list[str] = []
    for line_no, chunks in enumerate(lines, start=1):
        inner = "".join(chunks) or "&nbsp;"
        rows.append(
            f'<div class="code-line" data-line="{line_no}">'
            f'<span class="code-ln">{line_no}</span>'
            f'<span class="code-lc">{inner}</span>'
            "</div>"
        )

    return "".join(rows), lexer.name, len(lines)
