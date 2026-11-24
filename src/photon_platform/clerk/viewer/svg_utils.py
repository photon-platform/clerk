"""SVG profile detection, Shadow DOM markup preparation, and asset URI rewriting."""

from __future__ import annotations

import gzip
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

_XML_DECL_RE = re.compile(r"^\s*<\?xml\b[^>]*\?>\s*", re.IGNORECASE)
_XML_PI_RE = re.compile(r"<\?xml-stylesheet\b[^>]*\?>\s*", re.IGNORECASE)
_DOCTYPE_RE = re.compile(r"<!DOCTYPE\b[^>]*>\s*", re.IGNORECASE)
_SVG_OPEN_TAG_RE = re.compile(r"<svg\b[^>]*>", re.IGNORECASE | re.DOTALL)
_ATTR_RE = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_STYLE_BLOCK_RE = re.compile(r"(<style\b[^>]*>)(.*?)(</style>)", re.IGNORECASE | re.DOTALL)
_ROOT_SELECTOR_RE = re.compile(r"(?<![\w-]):root(?![\w-])")
_BODY_LIGHT_RE = re.compile(r"\bbody\.light-mode\b")
_BODY_DARK_RE = re.compile(r"\bbody\.dark-mode\b")
_IMAGE_TAG_RE = re.compile(r"<(?:image|feImage)\b[^>]*>", re.IGNORECASE | re.DOTALL)
_HREF_ATTR_RE = re.compile(
    r"""(?P<prefix>\b(?:xlink:)?href\s*=\s*)(?P<quote>["'])(?P<val>[^"']+)(?P=quote)""",
    re.IGNORECASE,
)

_SKIP_SCHEMES: tuple[str, ...] = (
    "http://",
    "https://",
    "data:",
    "svxiv://",
    "file://",
    "blob:",
    "//",
    "#",
)

_LAYER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("elements", re.compile(r"""\bid\s*=\s*["']elements["']""")),
    ("graphics", re.compile(r"""\bid\s*=\s*["']graphics["']""")),
    ("points", re.compile(r"""\bid\s*=\s*["']points["']""")),
    ("labels", re.compile(r"""\bid\s*=\s*["']labels["']""")),
    ("highlights", re.compile(r"""\bid\s*=\s*["']highlights["']""")),
    ("facsimile", re.compile(r"""\bclass\s*=\s*["'][^"']*\bfacsimile-img\b""")),
)


def read_svg_text(path: Path) -> str:
    """Read an ``.svg`` or gzip-compressed ``.svgz`` file as UTF-8 text.

    Args:
        path: Path to the SVG file.

    Returns:
        Decoded SVG source string.
    """
    if path.suffix.lower() == ".svgz":
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    return path.read_text(encoding="utf-8", errors="replace")


def _parse_svg_root_attrs(svg_text: str) -> dict[str, str]:
    """Extract attribute key/value pairs from the root ``<svg ...>`` tag."""
    match = _SVG_OPEN_TAG_RE.search(svg_text[:8192])
    if not match:
        match = _SVG_OPEN_TAG_RE.search(svg_text)
    if not match:
        return {}
    attrs: dict[str, str] = {}
    for attr_match in _ATTR_RE.finditer(match.group(0)):
        key = attr_match.group(1)
        val = attr_match.group(2) if attr_match.group(2) is not None else attr_match.group(3)
        attrs[key] = val or ""
    return attrs


def detect_svg_profile(svg_text: str, path: Path | None = None) -> str:
    """Auto-detect the matching GEOMETOR/PHOTON CSS profile for an SVG.

    Precedence:

    1. ``medallion``: root class includes ``medallion-coin`` or inline ``--med-bg``.
    2. ``publish``: root class includes ``euclid-graphic``, ``data-graphic-id`` attribute,
       or ``geom-line`` / ``geom-circle`` / ``geom-point`` semantic classes.
    3. ``explorer``: root ``id="drawing"`` or explorer structural layers
       (``id="elements"``/``id="graphics"``/``id="points"`` with ``non-scaling-stroke``
       or explorer classes).
    4. ``raw``: standalone SVG requiring no injected ecosystem stylesheet.

    Args:
        svg_text: Raw SVG XML markup.
        path: Optional file path for secondary naming hints.

    Returns:
        One of ``"medallion"``, ``"publish"``, ``"explorer"``, or ``"raw"``.
    """
    attrs = _parse_svg_root_attrs(svg_text)
    classes = set(attrs.get("class", "").split())
    root_id = attrs.get("id", "")
    head = svg_text[:16384]

    if "medallion-coin" in classes or "--med-bg" in head:
        return "medallion"

    if (
        "euclid-graphic" in classes
        or "data-graphic-id" in attrs
        or "geom-line" in head
        or "geom-circle" in head
        or "geom-point" in head
    ):
        return "publish"

    if root_id == "drawing":
        return "explorer"

    has_explorer_layers = (
        'id="elements"' in head or "id='elements'" in head
    ) and (
        'id="points"' in head
        or "id='points'" in head
        or 'id="graphics"' in head
        or "id='graphics'" in head
    )
    if has_explorer_layers and (
        "non-scaling-stroke" in head
        or "highlight-segment" in head
        or "central_line" in head
        or "sideline" in head
    ):
        return "explorer"

    if path is not None and path.name == "medallion.svg" and "layer-disc" in head:
        return "medallion"

    return "raw"


def is_relative_asset_href(href: str) -> bool:
    """Return True if an ``href`` points to a local relative asset."""
    stripped = href.strip()
    if not stripped:
        return False
    lowered = stripped.lower()
    return not any(lowered.startswith(prefix) for prefix in _SKIP_SCHEMES)


def extract_paired_image_href(svg_text: str) -> str | None:
    """Extract the relative asset href of a paired facsimile ``<image>`` if present.

    Prefers ``<image class="... facsimile-img ...">`` when multiple image tags exist.

    Args:
        svg_text: Raw SVG markup.

    Returns:
        Relative image href string, or ``None``.
    """
    fallback: str | None = None
    for tag_match in _IMAGE_TAG_RE.finditer(svg_text):
        tag = tag_match.group(0)
        href_match = _HREF_ATTR_RE.search(tag)
        if not href_match:
            continue
        val = href_match.group("val").strip()
        if not is_relative_asset_href(val):
            continue
        if "facsimile-img" in tag:
            return val
        if fallback is None:
            fallback = val
    return fallback


def rewrite_svg_asset_hrefs(
    svg_text: str,
    item_index: int,
    *,
    session_id: str = "0",
) -> str:
    """Rewrite relative ``<image>`` / ``<feImage>`` hrefs to ``svxiv://asset/...``.

    Ensures sibling facsimile PNGs (e.g. ``href="0003.g1.png"``) load cleanly inside
    Shadow DOM regardless of the custom ``svxiv://app/...`` document origin.

    Args:
        svg_text: Raw SVG markup.
        item_index: Zero-based index of the SVG in the active viewer list.
        session_id: Active viewer window session identifier.

    Returns:
        SVG markup with relative image hrefs rewritten to ``svxiv://asset/`` URIs.
    """

    def _rewrite_tag(tag_match: re.Match[str]) -> str:
        tag = tag_match.group(0)

        def _rewrite_attr(attr_match: re.Match[str]) -> str:
            val = attr_match.group("val")
            if not is_relative_asset_href(val):
                return attr_match.group(0)
            cleaned = val.strip().removeprefix("./")
            encoded = quote(cleaned, safe="/")
            new_uri = f"svxiv://asset/{session_id}/{item_index}/{encoded}"
            return f"{attr_match.group('prefix')}{attr_match.group('quote')}{new_uri}{attr_match.group('quote')}"

        return _HREF_ATTR_RE.sub(_rewrite_attr, tag)

    return _IMAGE_TAG_RE.sub(_rewrite_tag, svg_text)


def scope_inline_svg_styles(svg_text: str) -> str:
    """Adapt inline ``<style>`` blocks for Shadow DOM compatibility.

    Rewrites ``:root`` to ``:host, .svxiv-root`` and ``body.light-mode`` /
    ``body.dark-mode`` to ``.svxiv-root.light-mode`` / ``.svxiv-root.dark-mode``
    inside ``<style>`` tags only, leaving geometry and text content untouched.

    Args:
        svg_text: SVG markup string.

    Returns:
        SVG markup with Shadow-DOM-safe inline style selectors.
    """

    def _transform_style(match: re.Match[str]) -> str:
        open_tag, body, close_tag = match.group(1), match.group(2), match.group(3)
        body = _ROOT_SELECTOR_RE.sub(":host, .svxiv-root", body)
        body = _BODY_LIGHT_RE.sub(".svxiv-root.light-mode", body)
        body = _BODY_DARK_RE.sub(".svxiv-root.dark-mode", body)
        return f"{open_tag}{body}{close_tag}"

    return _STYLE_BLOCK_RE.sub(_transform_style, svg_text)


def prepare_svg_markup(
    svg_text: str,
    item_index: int,
    *,
    session_id: str = "0",
) -> str:
    """Prepare raw SVG text for safe Shadow DOM injection.

    Strips XML/DOCTYPE prolog declarations, rewrites relative ``<image>`` hrefs to
    ``svxiv://asset/`` URIs, and scopes inline ``<style>`` ``:root`` / ``body.light-mode``
    selectors.

    Args:
        svg_text: Raw SVG XML text from disk.
        item_index: Zero-based index of the SVG item.
        session_id: Active session identifier for ``svxiv://`` routing.

    Returns:
        Clean Shadow-DOM-ready SVG markup string.
    """
    cleaned = _XML_DECL_RE.sub("", svg_text, count=1)
    cleaned = _XML_PI_RE.sub("", cleaned)
    cleaned = _DOCTYPE_RE.sub("", cleaned)
    cleaned = rewrite_svg_asset_hrefs(cleaned, item_index, session_id=session_id)
    cleaned = scope_inline_svg_styles(cleaned)
    return cleaned.strip()


def extract_viewbox(svg_text: str) -> tuple[float, float, float, float] | None:
    """Parse the root ``viewBox`` attribute into ``(min_x, min_y, width, height)``.

    Args:
        svg_text: Raw SVG markup.

    Returns:
        Four-float tuple or ``None`` if absent/invalid.
    """
    attrs = _parse_svg_root_attrs(svg_text)
    raw = attrs.get("viewBox") or attrs.get("viewbox")
    if not raw:
        return None
    parts = re.split(r"[\s,]+", raw.strip())
    if len(parts) != 4:
        return None
    try:
        vals = tuple(float(p) for p in parts)
    except ValueError:
        return None
    return (vals[0], vals[1], vals[2], vals[3])


def _parse_numeric_length(raw: str | None) -> float | None:
    """Parse a simple SVG length attribute (e.g. ``"638"`` or ``"638px"``)."""
    if not raw:
        return None
    cleaned = raw.strip().lower()
    if cleaned.endswith("%"):
        return None
    cleaned = cleaned.removesuffix("px")
    try:
        val = float(cleaned)
    except ValueError:
        return None
    return val if val > 0 else None


def extract_svg_metadata(svg_text: str, path: Path | None = None) -> dict[str, Any]:
    """Extract structural metadata from an SVG for HUD, split-view, and rendering.

    Args:
        svg_text: Raw SVG markup.
        path: Optional file path.

    Returns:
        Dictionary with ``profile``, ``viewBox``, ``width``, ``height``,
        ``pairedHref``, ``hasFacsimile``, and ``layers``.
    """
    attrs = _parse_svg_root_attrs(svg_text)
    viewbox = extract_viewbox(svg_text)
    width = _parse_numeric_length(attrs.get("width"))
    height = _parse_numeric_length(attrs.get("height"))
    if width is None and viewbox is not None:
        width = viewbox[2]
    if height is None and viewbox is not None:
        height = viewbox[3]

    paired_href = extract_paired_image_href(svg_text)
    layers = [name for name, pat in _LAYER_PATTERNS if pat.search(svg_text)]

    return {
        "profile": detect_svg_profile(svg_text, path),
        "viewBox": list(viewbox) if viewbox is not None else None,
        "width": width,
        "height": height,
        "pairedHref": paired_href,
        "hasFacsimile": "facsimile" in layers or paired_href is not None,
        "layers": layers,
        "graphicId": attrs.get("data-graphic-id", ""),
    }


__all__ = [
    "detect_svg_profile",
    "extract_paired_image_href",
    "extract_svg_metadata",
    "extract_viewbox",
    "is_relative_asset_href",
    "prepare_svg_markup",
    "read_svg_text",
    "rewrite_svg_asset_hrefs",
    "scope_inline_svg_styles",
]
