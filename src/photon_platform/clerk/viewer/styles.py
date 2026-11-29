"""Custom CSS profile engine, theme tokens, and live stylesheet file watcher."""

from __future__ import annotations

import hashlib
import importlib.util
from collections.abc import Sequence
from pathlib import Path

from .models import PROFILES, THEMES

_WORKSPACE_PUBLISH_CSS = Path(
    "/home/phi/PROJECTS/photon-platform/publish/src/photon_platform/publish/"
    "themes/foundation/static/css/styles.css"
)
_WORKSPACE_EXPLORER_CSS = Path(
    "/home/phi/PROJECTS/geometor/explorer/src/geometor/explorer/static/css/geometor-svg.css"
)
_WORKSPACE_EXPLORER_LEGACY_CSS = Path(
    "/home/phi/PROJECTS/geometor/explorer/src/geometor/explorer/static/css/svg.css"
)

BASE_SHADOW_CSS: str = """\
:host {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  box-sizing: border-box;
  overflow: visible;
}

.svxiv-root {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  box-sizing: border-box;
}

.svxiv-root > svg {
  display: block;
  width: 100%;
  height: 100%;
  max-width: none !important;
  max-height: none !important;
  overflow: hidden;
}

.svxiv-root > svg#drawing,
.svxiv-root > svg.geometor-svg {
  width: 100% !important;
  height: 100% !important;
  max-height: none !important;
  border: none !important;
  border-radius: 0 !important;
}

.svxiv-root.svxiv-hide-elements #elements,
.svxiv-root.svxiv-hide-elements [data-layer="elements"] { display: none !important; }
.svxiv-root.svxiv-hide-graphics #graphics,
.svxiv-root.svxiv-hide-graphics [data-layer="graphics"] { display: none !important; }
.svxiv-root.svxiv-hide-points #points,
.svxiv-root.svxiv-hide-points [data-layer="points"] { display: none !important; }
.svxiv-root.svxiv-hide-labels #labels,
.svxiv-root.svxiv-hide-labels [data-layer="labels"] { display: none !important; }
.svxiv-root.svxiv-hide-highlights #highlights,
.svxiv-root.svxiv-hide-highlights [data-layer="highlights"] { display: none !important; }
.svxiv-root.svxiv-hide-facsimile .facsimile-img { opacity: 0 !important; }
"""

THEME_CSS_MAP: dict[str, str] = {
    "dark": """\
:host,
.svxiv-root {
  --book-bg: #1e1e20;
  --book-text: #d6cfc5;
  --book-border: #3d3934;
  --geom-font-sans: 'Fira Sans Condensed', 'Fira Sans', sans-serif;
  --geom-fg: #d6cfc5;
  --geom-bg: transparent;
  --geom-muted: #a1a1aa;
  --geom-point-stroke: #1e1e20;
  --geom-poly-fill: #d6cfc5;
  --geom-accent: #e8b85a;
  --geom-accent-bg: rgba(232, 184, 90, 0.12);
  --geom-accent-border: rgba(232, 184, 90, 0.55);
  --geom-assert: #5ec27e;
  --geom-assert-bg: rgba(94, 194, 126, 0.12);
  --geom-assert-border: rgba(94, 194, 126, 0.55);
  --geom-hyper: #60a5fa;
  --geom-rose: #fb7185;
  --geom-coincide: #38bdf8;
  --geom-coincide-bg: rgba(56, 189, 248, 0.14);
  --geom-coincide-border: rgba(56, 189, 248, 0.60);
  --background-color: #121212;
  --text-color: #e0e0e0;
  --accent-color: #161616;
  --border-color: #333333;
  --select-color: #00ffff;
}
""",
    "light": """\
:host,
.svxiv-root {
  --book-bg: #ffffff;
  --book-text: #18181b;
  --book-border: #d4d4d8;
  --geom-font-sans: 'Fira Sans Condensed', 'Fira Sans', sans-serif;
  --geom-fg: #18181b;
  --geom-bg: #ffffff;
  --geom-muted: #71717a;
  --geom-point-stroke: #ffffff;
  --geom-poly-fill: #000000;
  --geom-accent: #c88a1e;
  --geom-accent-bg: rgba(200, 138, 30, 0.12);
  --geom-accent-border: rgba(200, 138, 30, 0.55);
  --geom-assert: #16a34a;
  --geom-assert-bg: rgba(22, 163, 74, 0.10);
  --geom-assert-border: rgba(22, 163, 74, 0.50);
  --geom-hyper: #2563eb;
  --geom-rose: #be123c;
  --geom-coincide: #0891b2;
  --geom-coincide-bg: rgba(8, 145, 178, 0.12);
  --geom-coincide-border: rgba(8, 145, 178, 0.55);
  --background-color: #ffffff;
  --text-color: #000000;
  --accent-color: #f4f4f5;
  --border-color: #d4d4d8;
  --select-color: #0099cc;
}
""",
    "parchment": """\
:host,
.svxiv-root {
  --book-bg: #f8f5ee;
  --book-text: #231f1a;
  --book-border: #d6cbb8;
  --geom-font-sans: 'Fira Sans Condensed', 'Fira Sans', sans-serif;
  --geom-fg: #231f1a;
  --geom-bg: #f8f5ee;
  --geom-muted: #6b6358;
  --geom-point-stroke: #f8f5ee;
  --geom-poly-fill: #231f1a;
  --geom-accent: #b07f10;
  --geom-accent-bg: rgba(176, 127, 16, 0.14);
  --geom-accent-border: rgba(176, 127, 16, 0.55);
  --geom-assert: #15803d;
  --geom-assert-bg: rgba(21, 128, 61, 0.12);
  --geom-assert-border: rgba(21, 128, 61, 0.50);
  --geom-hyper: #1d4ed8;
  --geom-rose: #9f1239;
  --geom-coincide: #0e7490;
  --geom-coincide-bg: rgba(14, 116, 144, 0.12);
  --geom-coincide-border: rgba(14, 116, 144, 0.55);
  --background-color: #f8f5ee;
  --text-color: #231f1a;
  --accent-color: #f1eadc;
  --border-color: #d6cbb8;
  --select-color: #b07f10;
}
""",
    "print": """\
:host,
.svxiv-root {
  --book-bg: #ffffff;
  --book-text: #000000;
  --book-border: #000000;
  --geom-font-sans: 'Fira Sans Condensed', 'Fira Sans', sans-serif;
  --geom-fg: #000000;
  --geom-bg: #ffffff;
  --geom-muted: #52525b;
  --geom-point-stroke: #ffffff;
  --geom-poly-fill: #000000;
  --geom-accent: #b47814;
  --geom-accent-bg: rgba(180, 120, 20, 0.10);
  --geom-accent-border: rgba(180, 120, 20, 0.65);
  --geom-assert: #15803d;
  --geom-assert-bg: rgba(21, 128, 61, 0.10);
  --geom-assert-border: rgba(21, 128, 61, 0.65);
  --geom-hyper: #1d4ed8;
  --geom-rose: #9f1239;
  --geom-coincide: #0e7490;
  --geom-coincide-bg: rgba(14, 116, 144, 0.10);
  --geom-coincide-border: rgba(14, 116, 144, 0.65);
  --background-color: #ffffff;
  --text-color: #000000;
  --accent-color: #ffffff;
  --border-color: #333333;
  --select-color: #000000;
}
""",
    "checker": """\
:host,
.svxiv-root {
  --book-bg: transparent;
  --book-text: #d6cfc5;
  --book-border: #4a4a52;
  --geom-font-sans: 'Fira Sans Condensed', 'Fira Sans', sans-serif;
  --geom-fg: #d6cfc5;
  --geom-bg: transparent;
  --geom-muted: #a1a1aa;
  --geom-point-stroke: #1e1e20;
  --geom-poly-fill: #d6cfc5;
  --geom-accent: #e8b85a;
  --geom-accent-bg: rgba(232, 184, 90, 0.12);
  --geom-accent-border: rgba(232, 184, 90, 0.55);
  --geom-assert: #5ec27e;
  --geom-assert-bg: rgba(94, 194, 126, 0.12);
  --geom-assert-border: rgba(94, 194, 126, 0.55);
  --geom-hyper: #60a5fa;
  --geom-rose: #fb7185;
  --geom-coincide: #38bdf8;
  --geom-coincide-bg: rgba(56, 189, 248, 0.14);
  --geom-coincide-border: rgba(56, 189, 248, 0.60);
  --background-color: transparent;
  --text-color: #e0e0e0;
  --accent-color: transparent;
  --border-color: #555555;
  --select-color: #00ffff;
}
""",
}

BUNDLED_PUBLISH_CSS: str = """\
svg.euclid-graphic {
  font-family: var(--geom-font-sans, 'Fira Sans Condensed', 'Fira Sans', sans-serif);
  font-style: normal;
  font-weight: 700;
  background-color: var(--geom-bg, transparent);
}
svg.euclid-graphic .geom-line,
svg.euclid-graphic .line,
svg.euclid-graphic .element,
svg.euclid-graphic .graphic-seg,
svg.euclid-graphic :where(.geom-segment, .struct-segment, .Line, .Segment, .construct, .line-primary) {
  stroke: var(--geom-fg, #d6cfc5);
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
  fill: none;
}
svg.euclid-graphic .geom-bold {
  stroke: var(--geom-fg, #d6cfc5);
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
  fill: none;
}
svg.euclid-graphic .geom-circle,
svg.euclid-graphic .geom-curve,
svg.euclid-graphic .geom-ellipse,
svg.euclid-graphic :where(.Circle, .Curve, .conic-curve, .conic-locus) {
  stroke: var(--geom-fg, #d6cfc5);
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
  fill: none;
}
svg.euclid-graphic .geom-arc {
  stroke: var(--geom-fg, #d6cfc5);
  stroke-width: 1.6;
  stroke-linecap: round;
  fill: none;
}
svg.euclid-graphic .geom-dashed,
svg.euclid-graphic .geom-line-dashed,
svg.euclid-graphic .geom-arc-dashed,
svg.euclid-graphic .geom-aux,
svg.euclid-graphic .geom-Auxiliary,
svg.euclid-graphic .geom-construction,
svg.euclid-graphic :where(.aux-line, .aux-segment, .aux-circle, .auxiliary, .extension, .guide, .guide-line, .line-guide) {
  stroke: var(--geom-fg, #d6cfc5);
  stroke-width: 1.5;
  stroke-dasharray: 4, 3;
  stroke-linecap: round;
  stroke-linejoin: round;
  fill: none;
}
svg.euclid-graphic :where(.geom-accent-line, .geom-accent, .accent-line, .line-accent, .golden-segment, .golden-seg, .golden-major, .golden-minor, .geom-circle-accent) {
  stroke: var(--geom-accent, #e8b85a);
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
  fill: none;
}
svg.euclid-graphic :where(.geom-assert-line, .geom-assert, .line-result, .geom-circle-assert) {
  stroke: var(--geom-assert, #5ec27e);
  stroke-width: 2.1;
  stroke-linecap: round;
  stroke-linejoin: round;
  fill: none;
}
svg.euclid-graphic :where(.geom-hyper-line, .geom-hyper, .geom-circle-hyper) {
  stroke: var(--geom-hyper, #60a5fa);
  stroke-width: 2.1;
  stroke-linecap: round;
  stroke-linejoin: round;
  fill: none;
}
svg.euclid-graphic :where(.geom-rose-line, .geom-rose, .geom-circle-rose) {
  stroke: var(--geom-rose, #fb7185);
  stroke-width: 2.0;
  stroke-linecap: round;
  stroke-linejoin: round;
  fill: none;
}
svg.euclid-graphic .geom-polygon,
svg.euclid-graphic .poly,
svg.euclid-graphic .graphic-poly,
svg.euclid-graphic :where(.Polygon) {
  fill: var(--geom-poly-fill, #d6cfc5);
  fill-opacity: 0.04;
  stroke: none;
}
svg.euclid-graphic .geom-polygon-bordered,
svg.euclid-graphic .geom-polygon-stroked,
svg.euclid-graphic .geom-space {
  fill: var(--geom-poly-fill, #d6cfc5);
  fill-opacity: 0.04;
  stroke: var(--geom-fg, #d6cfc5);
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}
svg.euclid-graphic .geom-point,
svg.euclid-graphic .point,
svg.euclid-graphic :where(.Point, .pt, .pt-given) {
  fill: var(--geom-fg, #d6cfc5);
  stroke: var(--geom-point-stroke, #1e1e20);
  stroke-width: 1;
}
svg.euclid-graphic .geom-label,
svg.euclid-graphic .label,
svg.euclid-graphic .lbl {
  font-family: var(--geom-font-sans, 'Fira Sans Condensed', 'Fira Sans', sans-serif);
  font-size: 14.5px;
  font-weight: 700;
  font-style: normal;
  fill: var(--geom-fg, #d6cfc5);
  stroke: none;
  user-select: none;
}
svg.euclid-graphic .geom-overlay,
svg.euclid-graphic #highlights > * {
  opacity: 0;
  pointer-events: none;
}
svg.euclid-graphic [data-ref]:hover,
svg.euclid-graphic .highlight,
svg.euclid-graphic .geom-highlight-active {
  opacity: 1 !important;
  stroke: var(--geom-accent, #e8b85a) !important;
  stroke-opacity: 1 !important;
  cursor: pointer;
}
svg.euclid-graphic circle.geom-point:hover,
svg.euclid-graphic #points circle:hover {
  opacity: 1 !important;
  fill: var(--geom-accent, #e8b85a) !important;
  stroke: none !important;
}
svg.euclid-graphic text:hover {
  opacity: 1 !important;
  fill: var(--geom-accent, #e8b85a) !important;
  stroke: none !important;
}
svg.euclid-graphic[data-graphic-id="0003.g1"] {
  --geom-fg: #000000;
  --geom-point-stroke: #ffffff;
}
svg.euclid-graphic[data-graphic-id="0003.g1"] .geom-line,
svg.euclid-graphic[data-graphic-id="0003.g1"] .geom-circle {
  opacity: 0.25;
}
svg.euclid-graphic[data-graphic-id="0003.g1"] .geom-point {
  opacity: 0.35;
}
svg.euclid-graphic[data-graphic-id="0003.g1"] .geom-label {
  opacity: 0;
}
"""

BUNDLED_EXPLORER_CSS: str = """\
#drawing {
  width: 100%;
  height: 100%;
  cursor: default;
  background-color: var(--accent-color, #161616);
}
#points circle {
  fill: var(--text-color, #e0e0e0);
  stroke: var(--background-color, #121212);
  stroke-width: 3;
  vector-effect: non-scaling-stroke;
}
#points circle.given { fill: #6F6; }
#points circle.guide { fill: orange; stroke-dasharray: none; }
#points circle.selected, #points circle.target {
  stroke: var(--select-color, #0ff);
  fill: gold;
}
#elements line {
  fill: none;
  stroke: #999;
  stroke-width: 2;
  vector-effect: non-scaling-stroke;
}
#elements circle {
  fill: none;
  stroke: #C09;
  stroke-width: 2;
  vector-effect: non-scaling-stroke;
}
#elements line.golden, #elements circle.golden { stroke: gold; }
#elements .bisector { stroke-dasharray: 8, 4, 2, 4; }
#elements .guide { stroke: orange; stroke-dasharray: 2, 4; }
#graphics polyline {
  stroke: #36c9;
  fill: none;
  stroke-width: 8;
  vector-effect: non-scaling-stroke;
}
#graphics polygon {
  stroke: #36c9;
  fill: #36c3;
  stroke-width: 8;
  vector-effect: non-scaling-stroke;
}
.light-theme #points circle { fill: var(--text-color, #000); stroke: var(--background-color, #fff); }
.light-theme #points circle.given { fill: #090; }
.light-theme #elements line { stroke: #666; }
.light-theme #elements circle { stroke: #f0c; }
.light-theme #elements line.golden, .light-theme #elements circle.golden { stroke: #cc6; }
.light-theme #graphics polyline { stroke: #36c; }
.light-theme #graphics polygon { stroke: #36c; fill: #36c3; }
"""

BUNDLED_MEDALLION_CSS: str = """\
.svxiv-root[data-theme="dark"] .medallion-coin,
.svxiv-root[data-theme="checker"] .medallion-coin {
  --med-bg: #0d1017;
  --med-fg: #eef2f7;
  --med-det: #8e9db2;
  --med-scaf: #46566c;
  --med-gold: #d4af37;
}
.svxiv-root[data-theme="light"] .medallion-coin {
  --med-bg: #f8f5ee;
  --med-fg: #181c24;
  --med-det: #556173;
  --med-scaf: #9da8b8;
  --med-gold: #b07f10;
}
.svxiv-root[data-theme="parchment"] .medallion-coin {
  --med-bg: #f3ede0;
  --med-fg: #1f1b16;
  --med-det: #5c5346;
  --med-scaf: #a29785;
  --med-gold: #a87612;
}
.svxiv-root[data-theme="print"] .medallion-coin {
  --med-bg: #ffffff;
  --med-fg: #000000;
  --med-det: #3f3f46;
  --med-scaf: #71717a;
  --med-gold: #9a6b0c;
}
"""

_HERO_THEME_BRIDGE_CSS: str = """\
.svxiv-root[data-theme="dark"] svg.euclid-graphic,
.svxiv-root[data-theme="checker"] svg.euclid-graphic {
  --svg-bg: #141417;
  --ink: #f4f4f5;
  --muted: #94a3b8;
  --grid: rgba(148, 163, 184, 0.12);
  --circle: #38bdf8;
  --line: #94a3b8;
  --golden: #fbbf24;
  --accent: #2dd4bf;
  --poly-fill: rgba(56, 189, 248, 0.09);
  --golden-fill: rgba(251, 191, 36, 0.12);
  --pt-given: #f8fafc;
  --pt-found: #38bdf8;
  --pt-golden: #fbbf24;
  --halo: rgba(20, 20, 23, 0.92);
}
.svxiv-root[data-theme="light"] svg.euclid-graphic {
  --svg-bg: #fafaf9;
  --ink: #1c1917;
  --muted: #64748b;
  --grid: rgba(100, 116, 139, 0.14);
  --circle: #0284c7;
  --line: #475569;
  --golden: #d97706;
  --accent: #0d9488;
  --poly-fill: rgba(2, 132, 199, 0.08);
  --golden-fill: rgba(217, 119, 6, 0.12);
  --pt-given: #0f172a;
  --pt-found: #0284c7;
  --pt-golden: #d97706;
  --halo: rgba(250, 250, 249, 0.92);
}
.svxiv-root[data-theme="parchment"] svg.euclid-graphic {
  --svg-bg: #f8f5ee;
  --ink: #231f1a;
  --muted: #6b6358;
  --halo: rgba(248, 245, 238, 0.92);
}
.svxiv-root[data-theme="print"] svg.euclid-graphic {
  --svg-bg: #ffffff;
  --ink: #000000;
  --muted: #52525b;
  --halo: rgba(255, 255, 255, 0.96);
}
"""


def extract_css_rules_matching(css_text: str, needle: str) -> str:
    """Extract top-level CSS rules whose selector block contains ``needle``.

    Uses a brace-balanced scanner so multiline selectors, CSS comments, quoted
    strings, and ``:where(...)`` blocks are parsed cleanly without regex pitfalls.

    Args:
        css_text: Full CSS stylesheet text.
        needle: Substring that must appear in the rule's selector header.

    Returns:
        Concatenated matching CSS rules.
    """
    n = len(css_text)
    i = 0
    matched: list[str] = []

    while i < n:
        # Skip whitespace and comments before next rule
        while i < n:
            if css_text[i].isspace():
                i += 1
            elif css_text.startswith("/*", i):
                end = css_text.find("*/", i + 2)
                i = n if end == -1 else end + 2
            else:
                break
        if i >= n:
            break

        rule_start = i
        brace_open = -1
        in_str: str | None = None

        while i < n:
            ch = css_text[i]
            if in_str:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == in_str:
                    in_str = None
                i += 1
                continue
            if ch in ('"', "'"):
                in_str = ch
                i += 1
                continue
            if css_text.startswith("/*", i):
                end = css_text.find("*/", i + 2)
                i = n if end == -1 else end + 2
                continue
            if ch == "{":
                brace_open = i
                break
            if ch == ";":
                # At-rule without block (e.g. @import / @charset)
                i += 1
                break
            i += 1

        if brace_open == -1:
            continue

        selector = css_text[rule_start:brace_open]
        depth = 1
        i = brace_open + 1
        in_str = None
        while i < n and depth > 0:
            ch = css_text[i]
            if in_str:
                if ch == "\\" and i + 1 < n:
                    i += 2
                    continue
                if ch == in_str:
                    in_str = None
                i += 1
                continue
            if ch in ('"', "'"):
                in_str = ch
                i += 1
                continue
            if css_text.startswith("/*", i):
                end = css_text.find("*/", i + 2)
                i = n if end == -1 else end + 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            i += 1

        rule_block = css_text[rule_start:i]
        if needle in selector:
            matched.append(rule_block.strip())

    return "\n\n".join(matched)


def _locate_package_file(module_name: str, rel_path: str, fallback: Path) -> Path | None:
    """Resolve a static file inside an installed package or local workspace checkout."""
    try:
        spec = importlib.util.find_spec(module_name)
    except (ImportError, ModuleNotFoundError, ValueError):
        spec = None

    if spec and spec.submodule_search_locations:
        for loc in spec.submodule_search_locations:
            candidate = Path(loc) / rel_path
            if candidate.is_file():
                return candidate

    if fallback.is_file():
        return fallback
    return None


def load_publish_css() -> str:
    """Load the ``svg.euclid-graphic`` stylesheet slice from ``photon-platform/publish``.

    Falls back to :data:`BUNDLED_PUBLISH_CSS` when ``publish`` is unavailable.
    """
    css_path = _locate_package_file(
        "photon_platform.publish",
        "themes/foundation/static/css/styles.css",
        _WORKSPACE_PUBLISH_CSS,
    )
    if css_path is not None:
        try:
            extracted = extract_css_rules_matching(
                css_path.read_text(encoding="utf-8", errors="replace"),
                "svg.euclid-graphic",
            )
            if extracted:
                return f"{_HERO_THEME_BRIDGE_CSS}\n{extracted}"
        except OSError:
            pass
    return f"{_HERO_THEME_BRIDGE_CSS}\n{BUNDLED_PUBLISH_CSS}"


_EXPLORER_WEBKIT_MARKER_GUARD: str = """\
/* Guard WebKit markerUnits="strokeWidth" scaling on unit-viewBox #drawing SVGs */
svg#drawing #graphics polygon,
svg#drawing #graphics polyline,
svg#drawing #highlights .highlight-segment {
  marker-start: none;
  marker-mid: none;
  marker-end: none;
}
"""


def load_explorer_css() -> str:
    """Load canonical ``geometor-svg.css`` from ``geometor/explorer``, with legacy & bundled fallback."""
    css_path = _locate_package_file(
        "geometor.explorer",
        "static/css/geometor-svg.css",
        _WORKSPACE_EXPLORER_CSS,
    )
    if css_path is None:
        css_path = _locate_package_file(
            "geometor.explorer",
            "static/css/svg.css",
            _WORKSPACE_EXPLORER_LEGACY_CSS,
        )
    if css_path is not None:
        try:
            text = css_path.read_text(encoding="utf-8", errors="replace")
            if text.strip():
                return f"{text}\n{_EXPLORER_WEBKIT_MARKER_GUARD}"
        except OSError:
            pass
    return f"{BUNDLED_EXPLORER_CSS}\n{_EXPLORER_WEBKIT_MARKER_GUARD}"


def get_theme_css(theme: str) -> str:
    """Return CSS custom property declarations for the given viewer theme."""
    return THEME_CSS_MAP.get(theme if theme in THEMES else "dark", THEME_CSS_MAP["dark"])


def css_path_id(path: Path) -> str:
    """Compute a stable short identifier for a repo-local CSS path."""
    digest = hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()
    return digest[:12]


class StyleEngine:
    """Resolves, caches, and watches ecosystem, repo, and user CSS stylesheets."""

    def __init__(self, user_css_files: Sequence[Path] = ()) -> None:
        """Initialize the stylesheet engine.

        Args:
            user_css_files: Repeatable custom CSS files passed via ``--css``.
        """
        self.user_css_files: list[Path] = [Path(p).expanduser().resolve() for p in user_css_files]
        self._profile_cache: dict[str, str] = {}
        self._repo_css_map: dict[str, Path] = {}
        self._mtimes: dict[Path, tuple[int, int]] = {}
        for path in self.user_css_files:
            self._record_stat(path)

    def _record_stat(self, path: Path) -> tuple[int, int] | None:
        """Record ``(mtime_ns, size)`` for change detection."""
        try:
            st = path.stat()
        except OSError:
            return None
        sig = (st.st_mtime_ns, st.st_size)
        self._mtimes[path] = sig
        return sig

    def register_repo_css(self, path: Path | None) -> str | None:
        """Register a discovered repo-local ``custom.css`` and return its ID."""
        if path is None:
            return None
        resolved = path.resolve()
        cid = css_path_id(resolved)
        if cid not in self._repo_css_map:
            self._repo_css_map[cid] = resolved
            self._record_stat(resolved)
        return cid

    def get_profile_css(self, profile: str) -> str:
        """Return cached CSS text for a profile (``publish``, ``explorer``, ``medallion``, ``raw``)."""
        if profile not in PROFILES or profile in ("auto", "raw"):
            return ""
        if profile not in self._profile_cache:
            if profile == "publish":
                self._profile_cache[profile] = load_publish_css()
            elif profile == "explorer":
                self._profile_cache[profile] = load_explorer_css()
            elif profile == "medallion":
                self._profile_cache[profile] = BUNDLED_MEDALLION_CSS
        return self._profile_cache[profile]

    def get_user_css(self) -> str:
        """Read and concatenate all configured ``--css`` user stylesheets."""
        chunks: list[str] = []
        for path in self.user_css_files:
            try:
                content = path.read_text(encoding="utf-8", errors="replace")
                chunks.append(f"/* {path.name} */\n{content}")
                self._record_stat(path)
            except OSError:
                continue
        return "\n\n".join(chunks)

    def get_repo_css(self, css_id: str) -> str:
        """Read a registered repo-local ``custom.css`` by its short ID."""
        path = self._repo_css_map.get(css_id)
        if path is None:
            return ""
        try:
            self._record_stat(path)
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def clear_profile_cache(self) -> None:
        """Invalidate cached ecosystem profile CSS so reload picks up disk edits."""
        self._profile_cache.clear()

    def check_updates(self) -> dict[str, str]:
        """Poll watched user and repo CSS files for modifications on disk.

        Returns:
            Mapping of changed channel keys (``"user"`` or ``"repo:<id>"``) to
            freshly loaded CSS strings. Empty dict when nothing changed.
        """
        updates: dict[str, str] = {}

        user_changed = False
        for path in self.user_css_files:
            prev = self._mtimes.get(path)
            try:
                st = path.stat()
                curr = (st.st_mtime_ns, st.st_size)
            except OSError:
                curr = None
            if curr is not None and curr != prev:
                user_changed = True
                self._mtimes[path] = curr
        if user_changed:
            updates["user"] = self.get_user_css()

        for cid, path in list(self._repo_css_map.items()):
            prev = self._mtimes.get(path)
            try:
                st = path.stat()
                curr = (st.st_mtime_ns, st.st_size)
            except OSError:
                curr = None
            if curr is not None and curr != prev:
                self._mtimes[path] = curr
                updates[f"repo:{cid}"] = self.get_repo_css(cid)

        return updates


__all__ = [
    "BASE_SHADOW_CSS",
    "BUNDLED_EXPLORER_CSS",
    "BUNDLED_MEDALLION_CSS",
    "BUNDLED_PUBLISH_CSS",
    "THEME_CSS_MAP",
    "StyleEngine",
    "css_path_id",
    "extract_css_rules_matching",
    "get_theme_css",
    "load_explorer_css",
    "load_publish_css",
]
