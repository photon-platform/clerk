"""Comprehensive unit and WebKit2GTK integration tests for ``svxiv``."""

from __future__ import annotations

import gzip
import io
import json
import os
import stat
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from photon_platform.clerk.viewer.actions import (
    find_key_handler,
    run_key_handler,
    write_focus_pins,
)
from photon_platform.clerk.viewer.app import (
    ViewerDependencyError,
    ViewerSession,
    guess_mime_type,
    load_gtk_webkit,
)
from photon_platform.clerk.viewer.cli import main, parse_config
from photon_platform.clerk.viewer.daemon import (
    DaemonSocketListener,
    build_open_request,
    decode_message,
    encode_message,
    is_daemon_running,
    send_daemon_request,
)
from photon_platform.clerk.viewer.files import (
    discover_items,
    find_paired_raster,
    find_repo_css,
    parse_stdin_paths,
)
from photon_platform.clerk.viewer.models import PROFILES, THEMES, ViewerConfig
from photon_platform.clerk.viewer.renderer import compute_render_size, render_item_to_png
from photon_platform.clerk.viewer.styles import (
    StyleEngine,
    extract_css_rules_matching,
    get_theme_css,
    load_explorer_css,
    load_publish_css,
)
from photon_platform.clerk.viewer.svg_utils import (
    detect_svg_profile,
    extract_paired_image_href,
    extract_svg_metadata,
    extract_viewbox,
    prepare_svg_markup,
    read_svg_text,
    rewrite_svg_asset_hrefs,
    scope_inline_svg_styles,
)

# Real workspace fixture paths (used when available in the PHOTON/GEOMETOR workspace)
EUCLID_SVG = Path(
    "/home/phi/PROJECTS/geometor/euclid/docsrc/heath/volume_I/euclids_elements/0003.g1.svg"
)
ETC_SVG = Path("/home/phi/PROJECTS/geometor/etc/resources/centers/x-00001/x-00001.svg")
HERO_SVG = Path("/home/phi/PROJECTS/geometor/explorer/docsrc/_static/hero.svg")
MEDALLION_SVG = Path("/home/phi/PROJECTS/geometor/explorer/docsrc/_static/medallion.svg")

_MINI_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _has_webkit_and_display() -> bool:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    try:
        Gtk, _, _, _, _, _ = load_gtk_webkit()
    except ViewerDependencyError:
        return False
    ok, _ = Gtk.init_check([])
    return bool(ok)


# ---------------------------------------------------------------------------
# 1. File discovery, stdin parsing, paired raster & repo CSS resolution
# ---------------------------------------------------------------------------


def test_discover_items_mixed_and_recursive_skips_ignored_dirs(tmp_path: Path) -> None:
    """Discover SVGs + rasters naturally sorted while skipping VCS/build directories."""
    (tmp_path / "a10.svg").write_text("<svg viewBox='0 0 10 10'/>", encoding="utf-8")
    (tmp_path / "a2.svg").write_text("<svg viewBox='0 0 10 10'/>", encoding="utf-8")
    (tmp_path / "a2.png").write_bytes(_MINI_PNG)
    (tmp_path / "photo.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBP")
    (tmp_path / "notes.txt").write_text("ignore me", encoding="utf-8")

    nested = tmp_path / "sub"
    nested.mkdir()
    (nested / "nested.svg").write_text("<svg/>", encoding="utf-8")

    for skip in (".git", ".venv", "__pycache__", "node_modules", ".doctrees"):
        d = tmp_path / skip
        d.mkdir()
        (d / "hidden.svg").write_text("<svg/>", encoding="utf-8")

    # Non-recursive excludes sub/
    flat = discover_items([str(tmp_path)], recursive=False, base_dir=tmp_path)
    assert [it.path.name for it in flat] == ["a2.png", "a2.svg", "a10.svg", "photo.webp"]
    svg_a2 = next(it for it in flat if it.path.name == "a2.svg")
    assert svg_a2.kind == "svg"
    assert svg_a2.paired_raster == (tmp_path / "a2.png").resolve()

    # Recursive includes sub/ but skips all ignored dirs
    deep = discover_items([str(tmp_path)], recursive=True, base_dir=tmp_path)
    names = [it.path.name for it in deep]
    assert "nested.svg" in names
    assert "hidden.svg" not in names


def test_discover_items_stdin_and_deduplication(tmp_path: Path) -> None:
    """Parse newline-delimited stdin via -i or '-' and preserve explicit order."""
    f1 = tmp_path / "second.svg"
    f2 = tmp_path / "first.png"
    f1.write_text("<svg/>", encoding="utf-8")
    f2.write_bytes(_MINI_PNG)

    stream = io.StringIO(f"{f1}\n\n{f2}\n{f1}\n/nonexistent/file.svg\n")
    items = discover_items(["-"], stdin_stream=stream, base_dir=tmp_path)
    assert [it.path for it in items] == [f1.resolve(), f2.resolve()]
    assert [it.index for it in items] == [0, 1]

    # NUL-delimited stdin support
    nul_stream = io.StringIO(f"{f2}\0{f1}\0")
    assert parse_stdin_paths(nul_stream) == [str(f2), str(f1)]


def test_find_repo_css_respects_git_boundary(tmp_path: Path) -> None:
    """Walk upward to docsrc/_static/css/custom.css and stop at .git boundary."""
    outer_css = tmp_path / "docsrc" / "_static" / "css" / "custom.css"
    outer_css.parent.mkdir(parents=True)
    outer_css.write_text("/* outer */", encoding="utf-8")

    repo = tmp_path / "myrepo"
    (repo / ".git").mkdir(parents=True)
    inner_dir = repo / "docsrc" / "book_i"
    inner_dir.mkdir(parents=True)
    plate = inner_dir / "plate.svg"
    plate.write_text("<svg/>", encoding="utf-8")

    # Stops at repo/.git so does NOT pick up outer_css
    assert find_repo_css(plate) is None

    inner_css = repo / "docsrc" / "_static" / "css" / "custom.css"
    inner_css.parent.mkdir(parents=True)
    inner_css.write_text("svg.euclid-graphic { stroke: gold; }", encoding="utf-8")
    assert find_repo_css(plate) == inner_css


def test_find_paired_raster_and_svgz_reading(tmp_path: Path) -> None:
    """Support gzipped .svgz files and sibling raster discovery."""
    svgz = tmp_path / "plate.svgz"
    with gzip.open(svgz, "wt", encoding="utf-8") as fh:
        fh.write('<svg class="euclid-graphic" viewBox="0 0 100 50"></svg>')
    png = tmp_path / "plate.png"
    png.write_bytes(_MINI_PNG)

    assert find_paired_raster(svgz) == png
    assert "euclid-graphic" in read_svg_text(svgz)


# ---------------------------------------------------------------------------
# 2. SVG profile auto-detection, relative href rewriting, Shadow DOM scoping
# ---------------------------------------------------------------------------


def test_detect_svg_profile_synthetic_and_workspace() -> None:
    """Auto-detect publish, explorer, medallion, and raw profiles accurately."""
    assert detect_svg_profile('<svg class="euclid-graphic"><line class="geom-line"/></svg>') == "publish"
    assert (
        detect_svg_profile('<svg class="euclid-graphic medallion-coin"><circle/></svg>')
        == "medallion"
    )
    assert detect_svg_profile('<svg id="drawing" viewBox="-1 -1 2 2"></svg>') == "explorer"
    assert (
        detect_svg_profile(
            '<svg><g id="elements"><line class="sideline" vector-effect="non-scaling-stroke"/></g>'
            '<g id="points"/></svg>'
        )
        == "explorer"
    )
    assert detect_svg_profile('<svg viewBox="0 0 100 100"><rect width="10" height="10"/></svg>') == "raw"

    # Verify against real workspace SVGs when available
    if EUCLID_SVG.is_file():
        assert detect_svg_profile(EUCLID_SVG.read_text(encoding="utf-8"), EUCLID_SVG) == "publish"
    if ETC_SVG.is_file():
        assert detect_svg_profile(ETC_SVG.read_text(encoding="utf-8"), ETC_SVG) == "explorer"
    if HERO_SVG.is_file():
        assert detect_svg_profile(HERO_SVG.read_text(encoding="utf-8"), HERO_SVG) == "publish"
    if MEDALLION_SVG.is_file():
        assert (
            detect_svg_profile(MEDALLION_SVG.read_text(encoding="utf-8"), MEDALLION_SVG)
            == "medallion"
        )


def test_rewrite_svg_asset_hrefs_and_prepare_markup() -> None:
    """Rewrite relative <image href> & xlink:href while preserving data:/http:/# URIs."""
    raw = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 638 816" class="euclid-graphic">\n'
        "  <style>:root { --geom-fg: #000; } body.light-mode .medallion-coin { --med-bg: #fff; }</style>\n"
        '  <image class="facsimile-img" href="0003.g1.png" width="638" height="816" />\n'
        '  <image xlink:href="./scans/plate 01.png" width="100" height="100" />\n'
        '  <image href="data:image/png;base64,AAAA" width="1" height="1" />\n'
        '  <image href="https://example.org/ext.png" width="1" height="1" />\n'
        '  <a href="relative-link.html"><text>Link</text></a>\n'
        "</svg>"
    )
    assert extract_paired_image_href(raw) == "0003.g1.png"
    assert extract_viewbox(raw) == (0.0, 0.0, 638.0, 816.0)

    rewritten = rewrite_svg_asset_hrefs(raw, 7, session_id="abc")
    assert 'href="svxiv://asset/abc/7/0003.g1.png"' in rewritten
    assert 'xlink:href="svxiv://asset/abc/7/scans/plate%2001.png"' in rewritten
    assert 'href="data:image/png;base64,AAAA"' in rewritten
    assert 'href="https://example.org/ext.png"' in rewritten
    assert 'href="relative-link.html"' in rewritten  # <a> link untouched

    scoped = scope_inline_svg_styles(rewritten)
    assert ":host, .svxiv-root { --geom-fg: #000; }" in scoped
    assert ".svxiv-root.light-mode .medallion-coin" in scoped

    prepared = prepare_svg_markup(raw, 7, session_id="abc")
    assert not prepared.startswith("<?xml")
    assert "<!DOCTYPE" not in prepared
    assert prepared.startswith("<svg")


def test_extract_svg_metadata_real_euclid_and_etc() -> None:
    """Verify metadata extraction on real Euclid and ETC SVGs."""
    if EUCLID_SVG.is_file():
        meta = extract_svg_metadata(EUCLID_SVG.read_text(encoding="utf-8"), EUCLID_SVG)
        assert meta["profile"] == "publish"
        assert meta["viewBox"] == [0.0, 0.0, 638.0, 816.0]
        assert meta["pairedHref"] == "0003.g1.png"
        assert meta["hasFacsimile"] is True
        assert set(meta["layers"]) >= {"elements", "graphics", "points", "labels", "highlights", "facsimile"}

    if ETC_SVG.is_file():
        meta = extract_svg_metadata(ETC_SVG.read_text(encoding="utf-8"), ETC_SVG)
        assert meta["profile"] == "explorer"
        assert meta["viewBox"] is not None
        assert meta["viewBox"][2] == pytest.approx(1.22, rel=1e-4)
        assert meta["viewBox"][3] == pytest.approx(0.915, rel=1e-4)


# ---------------------------------------------------------------------------
# 3. CSS Profile Engine & Live Watcher
# ---------------------------------------------------------------------------


def test_extract_css_rules_matching_brace_balanced() -> None:
    """Extract only matching top-level rules including :where() selectors."""
    sample = """
    /* Leading comment */
    body { color: white; }
    svg.euclid-graphic :where(.geom-line, .Segment) {
      stroke: var(--geom-fg);
      /* nested { brace } in comment */
      content: "{not a brace}";
    }
    @media print {
      .other { display: none; }
    }
    svg.euclid-graphic[data-graphic-id="0003.g1"] .geom-point { opacity: 0.35; }
    """
    extracted = extract_css_rules_matching(sample, "svg.euclid-graphic")
    assert "body { color: white; }" not in extracted
    assert "@media print" not in extracted
    assert ":where(.geom-line, .Segment)" in extracted
    assert 'data-graphic-id="0003.g1"' in extracted


def test_style_engine_profiles_themes_and_live_watcher(tmp_path: Path) -> None:
    """Verify dynamic CSS loading, all themes, and live mtime/size change polling."""
    pub_css = load_publish_css()
    assert "svg.euclid-graphic" in pub_css
    assert "--geom-fg" in pub_css

    exp_css = load_explorer_css()
    assert "non-scaling-stroke" in exp_css
    assert ".light-theme" in exp_css

    for theme in THEMES:
        css = get_theme_css(theme)
        assert "--geom-fg:" in css
        assert "--background-color:" in css

    user_css = tmp_path / "override.css"
    user_css.write_text(".geom-line { stroke: red; }", encoding="utf-8")
    repo_css = tmp_path / "custom.css"
    repo_css.write_text(".geom-circle { stroke: cyan; }", encoding="utf-8")

    engine = StyleEngine([user_css])
    repo_id = engine.register_repo_css(repo_css)
    assert repo_id is not None
    assert "stroke: red" in engine.get_user_css()
    assert "stroke: cyan" in engine.get_repo_css(repo_id)
    assert engine.get_profile_css("raw") == ""
    assert engine.check_updates() == {}

    # Modify user_css and verify live watcher picks it up
    user_css.write_text(".geom-line { stroke: lime; stroke-width: 4; }", encoding="utf-8")
    updates = engine.check_updates()
    assert "user" in updates
    assert "stroke: lime" in updates["user"]
    assert engine.check_updates() == {}


# ---------------------------------------------------------------------------
# 4. Zero-Copy svxiv:// URI Router (pure Python, no GTK needed)
# ---------------------------------------------------------------------------


def test_viewer_session_uri_routing(tmp_path: Path) -> None:
    """Verify all svxiv:// URI endpoints serve exact status, MIME type, and bytes."""
    svg_file = tmp_path / "plate.svg"
    png_file = tmp_path / "plate.png"
    user_css = tmp_path / "user.css"
    png_file.write_bytes(_MINI_PNG)
    svg_file.write_text(
        '<svg class="euclid-graphic" viewBox="0 0 200 100">'
        '<image class="facsimile-img" href="plate.png" width="200" height="100"/>'
        "</svg>",
        encoding="utf-8",
    )
    user_css.write_text(".geom-line { stroke: gold; }", encoding="utf-8")

    items = discover_items([str(svg_file), str(png_file)], base_dir=tmp_path)
    cfg = ViewerConfig(css_files=[user_css], theme="parchment", profile="auto", start_index=1)
    session = ViewerSession(items, cfg, session_id="s42")

    # Static shell
    status, mime, body = session.handle_uri("svxiv://app/s42/index.html")
    assert status == 200 and "text/html" in mime and b"viewer.js" in body
    status, mime, _ = session.handle_uri("svxiv://app/s42/viewer.js")
    assert status == 200 and "javascript" in mime
    status, _, _ = session.handle_uri("svxiv://app/s42/../app.py")
    assert status in (403, 404)

    # Item list JSON
    status, mime, body = session.handle_uri("svxiv://list/s42")
    assert status == 200 and "json" in mime
    data = json.loads(body)
    assert data["session"] == "s42"
    assert data["config"]["theme"] == "parchment"
    assert len(data["items"]) == 2

    # Prepared SVG JSON
    status, mime, body = session.handle_uri("svxiv://svg/s42/0")
    assert status == 200 and "json" in mime
    svg_json = json.loads(body)
    assert svg_json["profile"] == "publish"
    assert "svxiv://asset/s42/0/plate.png" in svg_json["markup"]
    assert svg_json["pairedUrl"] == "svxiv://asset/s42/0/plate.png"

    # Sibling asset streaming
    status, mime, body = session.handle_uri("svxiv://asset/s42/0/plate.png")
    assert status == 200 and mime == "image/png" and body == _MINI_PNG

    # Direct raster streaming
    status, mime, body = session.handle_uri("svxiv://item/s42/1")
    assert status == 200 and mime == "image/png" and body == _MINI_PNG

    # CSS channels
    for route_uri in (
        "svxiv://css/s42/base",
        "svxiv://css/s42/theme/light",
        "svxiv://css/s42/profile/publish",
        "svxiv://css/s42/profile/explorer",
        "svxiv://css/s42/profile/medallion",
        "svxiv://css/s42/profile/raw",
        "svxiv://css/s42/user",
    ):
        st, mt, _ = session.handle_uri(route_uri)
        assert st == 200 and "text/css" in mt

    assert guess_mime_type(Path("demo.svg")) == "image/svg+xml; charset=utf-8"


# ---------------------------------------------------------------------------
# 5. CLI Parsing, -o Output Contract, Focus Pinning & External Key-Handler
# ---------------------------------------------------------------------------


def test_cli_parse_config_all_flags(tmp_path: Path) -> None:
    """Verify full sxiv-compatible flag parsing."""
    css1 = tmp_path / "a.css"
    css2 = tmp_path / "b.css"
    cfg, sock = parse_config(
        [
            "-t",
            "-o",
            "-b",
            "-f",
            "-n",
            "3",
            "-r",
            "-i",
            "--css",
            str(css1),
            "--css",
            str(css2),
            "--theme",
            "parchment",
            "--profile",
            "explorer",
            "--no-daemon",
            "--render",
            str(tmp_path / "out.png"),
            "--width",
            "1600",
            "--height",
            "900",
            "foo.svg",
        ]
    )
    assert sock is None
    assert cfg.thumbnail_mode is True
    assert cfg.output_marked is True
    assert cfg.hide_bar is True
    assert cfg.fullscreen is True
    assert cfg.start_index == 3
    assert cfg.recursive is True
    assert cfg.from_stdin is True
    assert cfg.css_files == [css1.resolve(), css2.resolve()]
    assert cfg.theme == "parchment"
    assert cfg.profile == "explorer"
    assert cfg.no_daemon is True
    assert cfg.render_output == tmp_path / "out.png"
    assert (cfg.render_width, cfg.render_height) == (1600, 900)
    assert cfg.paths == ["foo.svg"]
    assert set(THEMES) == {"dark", "light", "parchment", "print", "checker"}
    assert set(PROFILES) == {"auto", "publish", "explorer", "medallion", "raw"}


def test_cli_output_marked_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure -o emits marked paths cleanly to stdout on exit."""
    f1 = tmp_path / "one.svg"
    f2 = tmp_path / "two.svg"
    f1.write_text("<svg/>", encoding="utf-8")
    f2.write_text("<svg/>", encoding="utf-8")

    monkeypatch.setattr(
        "photon_platform.clerk.viewer.cli.run_standalone",
        lambda items, cfg: [str(f2.resolve())],
    )
    out = io.StringIO()
    err = io.StringIO()
    rc = main(["--no-daemon", "-o", str(f1), str(f2)], stdout=out, stderr=err)
    assert rc == 0
    assert out.getvalue() == f"{f2.resolve()}\n"
    assert err.getvalue() == ""


def test_write_focus_pins_and_key_handler(tmp_path: Path) -> None:
    """Verify Clerk focus.json atomic pinning and sxiv key-handler protocol."""
    a = tmp_path / "a.svg"
    b = tmp_path / "b.png"
    a.write_text("<svg/>", encoding="utf-8")
    b.write_bytes(_MINI_PNG)

    focus_file = tmp_path / "state" / "clerk" / "focus.json"
    written = write_focus_pins([a, b], focus_file=focus_file)
    assert written == focus_file
    payload = json.loads(focus_file.read_text(encoding="utf-8"))
    assert payload["source"] == "svxiv"
    assert payload["count"] == 2
    assert payload["primary"] == str(a.resolve())
    assert payload["items"] == [str(a.resolve()), str(b.resolve())]

    # Key handler discovery prefers svxiv over sxiv
    cfg_home = tmp_path / "cfg"
    sxiv_h = cfg_home / "sxiv" / "exec" / "key-handler"
    sxiv_h.parent.mkdir(parents=True)
    sxiv_h.write_text("#!/bin/sh\necho sxiv:$1\ncat\n", encoding="utf-8")
    sxiv_h.chmod(sxiv_h.stat().st_mode | stat.S_IEXEC)
    assert find_key_handler(cfg_home) == sxiv_h

    svxiv_h = cfg_home / "svxiv" / "exec" / "key-handler"
    svxiv_h.parent.mkdir(parents=True)
    svxiv_h.write_text("#!/bin/sh\necho svxiv:$1\ncat\n", encoding="utf-8")
    svxiv_h.chmod(svxiv_h.stat().st_mode | stat.S_IEXEC)
    assert find_key_handler(cfg_home) == svxiv_h

    rc, stdout, stderr = run_key_handler("e", [a, b], handler_path=svxiv_h)
    assert rc == 0
    assert stderr == ""
    lines = stdout.strip().splitlines()
    assert lines[0] == "svxiv:e"
    assert lines[1:] == [str(a), str(b)]


# ---------------------------------------------------------------------------
# 6. Warm Daemon Protocol & AF_UNIX Socket Round-Trip
# ---------------------------------------------------------------------------


def test_daemon_protocol_and_unix_socket_roundtrip(tmp_path: Path) -> None:
    """Verify JSON-RPC framing, config round-trip, ping, open (-o), and quit."""
    cfg = ViewerConfig(
        paths=["a.svg"],
        thumbnail_mode=True,
        output_marked=True,
        theme="light",
        profile="publish",
        css_files=[tmp_path / "x.css"],
    )
    restored = ViewerConfig.from_dict(cfg.to_dict())
    assert restored.thumbnail_mode is True
    assert restored.output_marked is True
    assert restored.theme == "light"
    assert restored.profile == "publish"
    assert restored.css_files == [tmp_path / "x.css"]

    req = build_open_request(["/tmp/a.svg", "/tmp/b.svg"], cfg, cwd=tmp_path)
    assert decode_message(encode_message(req)) == req

    sock_path = tmp_path / "svxiv.sock"
    stop_ev = threading.Event()

    def _on_open(request: dict[str, object], respond: object) -> None:
        assert callable(respond)
        items = request["items"]
        assert isinstance(items, list)
        respond({"ok": True, "marked": [items[-1]], "exit_code": 0})

    listener = DaemonSocketListener(
        on_open=_on_open,
        on_shutdown=stop_ev.set,
        socket_path=sock_path,
    )
    listener.start()

    def _serve() -> None:
        while not stop_ev.is_set():
            listener.accept_once()
            time.sleep(0.01)

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()
    try:
        assert is_daemon_running(sock_path) is True
        reply = send_daemon_request(req, socket_path=sock_path, timeout=2.0)
        assert reply == {"ok": True, "marked": ["/tmp/b.svg"], "exit_code": 0}
        quit_reply = send_daemon_request({"cmd": "quit"}, socket_path=sock_path, timeout=2.0)
        assert quit_reply.get("shutdown") is True
        stop_ev.wait(timeout=2.0)
        assert stop_ev.is_set()
    finally:
        stop_ev.set()
        thread.join(timeout=2.0)
        listener.close()
        assert not sock_path.exists()


def test_compute_render_size_viewbox_aspect(tmp_path: Path) -> None:
    """Derive offscreen render height from SVG viewBox aspect ratio."""
    svg = tmp_path / "wide.svg"
    svg.write_text('<svg viewBox="0 0 200 100"></svg>', encoding="utf-8")
    items = discover_items([str(svg)], base_dir=tmp_path)
    assert compute_render_size(items[0], width=1000, height=0) == (1000, 500)
    assert compute_render_size(items[0], width=800, height=600) == (800, 600)


# ---------------------------------------------------------------------------
# 7. Real GTK3 + WebKit2GTK 2.50 Offscreen Rendering Integration Tests
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not _has_webkit_and_display(),
    reason="Requires PyGObject + WebKit2GTK 4.0 and an active X11/Wayland/Xvfb display",
)
def test_webkit2_offscreen_render_dark_vs_light_and_real_svgs(tmp_path: Path) -> None:
    """Render real workspace SVGs offscreen via WebKit2GTK and verify theme pixel delta."""
    sample_svgs = [p for p in (EUCLID_SVG, ETC_SVG, HERO_SVG, MEDALLION_SVG) if p.is_file()]
    if not sample_svgs:
        fallback = tmp_path / "fallback.svg"
        fallback.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" class="euclid-graphic" viewBox="0 0 200 200">'
            '<circle class="geom-circle" cx="100" cy="100" r="60"/>'
            '<line class="geom-line" x1="20" y1="100" x2="180" y2="100"/>'
            "</svg>",
            encoding="utf-8",
        )
        sample_svgs = [fallback]

    for svg_path in sample_svgs:
        items = discover_items([str(svg_path)])
        assert items
        dark_png = tmp_path / f"{svg_path.stem}_dark.png"
        light_png = tmp_path / f"{svg_path.stem}_light.png"

        render_item_to_png(
            items[0],
            dark_png,
            ViewerConfig(theme="dark", profile="auto", render_width=400, render_height=0),
        )
        render_item_to_png(
            items[0],
            light_png,
            ViewerConfig(theme="light", profile="auto", render_width=400, render_height=0),
        )

        dark_bytes = dark_png.read_bytes()
        light_bytes = light_png.read_bytes()
        assert dark_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        assert light_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        assert len(dark_bytes) > 500
        assert len(light_bytes) > 500
        # Dark and light themes must produce visibly different rendered images
        assert dark_bytes != light_bytes


@pytest.mark.skipif(
    not _has_webkit_and_display(),
    reason="Requires PyGObject + WebKit2GTK 4.0 and an active X11/Wayland/Xvfb display",
)
def test_webkit2_interactive_window_grid_filter_mark_quit(tmp_path: Path) -> None:
    """Exercise SvxivWindow, virtual grid, '/' filter, 'm' mark, and 'q' -o emission."""
    from photon_platform.clerk.viewer.app import SvxivWindow

    Gtk, _, _, GLib, _, _ = load_gtk_webkit()

    f1 = tmp_path / "alpha.svg"
    f2 = tmp_path / "beta.svg"
    f1.write_text('<svg class="euclid-graphic" viewBox="0 0 100 100"><circle cx="50" cy="50" r="30"/></svg>', encoding="utf-8")
    f2.write_text('<svg id="drawing" viewBox="0 0 100 100"><line x1="0" y1="0" x2="100" y2="100"/></svg>', encoding="utf-8")

    items = discover_items([str(tmp_path)], base_dir=tmp_path)
    cfg = ViewerConfig(thumbnail_mode=True, output_marked=True, theme="dark", profile="auto")
    session = ViewerSession(items, cfg)
    marked_out: list[str] = []

    win = SvxivWindow(session, on_closed=lambda m: (marked_out.extend(m), Gtk.main_quit()))
    win.show()

    def _drive() -> bool:
        script = (
            "window.dispatchEvent(new KeyboardEvent('keydown', { key: '/' }));"
            "const inp = document.getElementById('filter-input');"
            "inp.value = 'beta';"
            "inp.dispatchEvent(new Event('input'));"
            "window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));"
            "window.dispatchEvent(new KeyboardEvent('keydown', { key: 'm' }));"
            "window.dispatchEvent(new KeyboardEvent('keydown', { key: 'q' }));"
        )
        win.webview.evaluate_javascript(script, -1, None, None, None, None)
        return False

    GLib.timeout_add(600, _drive)
    timeout_id = GLib.timeout_add(6000, Gtk.main_quit)
    Gtk.main()
    GLib.source_remove(timeout_id)

    assert marked_out == [str(f2.resolve())]


def test_viewer_assets_avoid_lazy_detached_img_and_gpu_scale_blur() -> None:
    """Guard against detached loading='lazy' PNG grid deadlock and GPU scale blur."""
    static_dir = Path(__file__).resolve().parents[1] / "src/photon_platform/clerk/viewer/static"
    js_text = (static_dir / "viewer.js").read_text(encoding="utf-8")
    css_text = (static_dir / "viewer.css").read_text(encoding="utf-8")
    assert 'img.loading = "lazy"' not in js_text
    assert "MAX_STAGE_DIM" in js_text
    assert "will-change: transform" not in css_text


@pytest.mark.skipif(
    not _has_webkit_and_display(),
    reason="Requires PyGObject + WebKit2GTK 4.0 and an active X11/Wayland/Xvfb display",
)
def test_webkit2_grid_png_thumbnails_and_crisp_svg_zoom(tmp_path: Path) -> None:
    """Verify multiple PNG tiles load in grid mode and zoomed SVG uses layout width."""
    from photon_platform.clerk.viewer.app import SvxivWindow

    Gtk, _, _, GLib, _, _ = load_gtk_webkit()

    p1 = tmp_path / "01_a.png"
    p2 = tmp_path / "02_b.png"
    s1 = tmp_path / "03_c.svg"
    p1.write_bytes(_MINI_PNG)
    p2.write_bytes(_MINI_PNG)
    s1.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" class="euclid-graphic" viewBox="0 0 400 300">'
        '<circle class="geom-circle" cx="200" cy="150" r="100"/>'
        "</svg>",
        encoding="utf-8",
    )

    items = discover_items([str(tmp_path)], base_dir=tmp_path)
    cfg = ViewerConfig(thumbnail_mode=True, theme="dark", profile="auto")
    session = ViewerSession(items, cfg)
    probe_results: dict[str, Any] = {}

    win = SvxivWindow(session, on_closed=lambda _m: Gtk.main_quit())
    win.show()

    def _finish_zoom(_wv: Any, res: Any) -> None:
        val = win.webview.evaluate_javascript_finish(res)
        probe_results["zoom"] = json.loads(val.to_string()) if val else {}
        win.window.destroy()
        Gtk.main_quit()

    def _check_zoom() -> bool:
        win.webview.evaluate_javascript(
            "JSON.stringify({"
            "w: parseFloat(document.getElementById('stage-frame').style.width || '0'),"
            "transform: document.getElementById('stage-frame').style.transform"
            "})",
            -1,
            None,
            None,
            None,
            _finish_zoom,
        )
        return False

    def _finish_grid(_wv: Any, res: Any) -> None:
        val = win.webview.evaluate_javascript_finish(res)
        probe_results["grid"] = json.loads(val.to_string()) if val else {}
        # Jump to SVG tile (index 2 -> '3g'), open single view, zoom in 4x
        win.webview.evaluate_javascript(
            "window.dispatchEvent(new KeyboardEvent('keydown', { key: '3' }));"
            "window.dispatchEvent(new KeyboardEvent('keydown', { key: 'g' }));"
            "window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));"
            "setTimeout(() => {"
            "  for (let i = 0; i < 4; i++) {"
            "    window.dispatchEvent(new KeyboardEvent('keydown', { key: '+' }));"
            "  }"
            "}, 150);",
            -1,
            None,
            None,
            None,
            None,
        )
        GLib.timeout_add(450, _check_zoom)

    def _check_grid() -> bool:
        win.webview.evaluate_javascript(
            "JSON.stringify({"
            "imgs: document.querySelectorAll('.grid-tile .tile-preview img').length,"
            "placeholders: document.querySelectorAll('.grid-tile .tile-placeholder').length"
            "})",
            -1,
            None,
            None,
            None,
            _finish_grid,
        )
        return False

    GLib.timeout_add(700, _check_grid)
    timeout_id = GLib.timeout_add(8000, Gtk.main_quit)
    Gtk.main()
    GLib.source_remove(timeout_id)

    assert probe_results["grid"] == {"imgs": 2, "placeholders": 0}
    assert probe_results["zoom"]["transform"] == "none"
    assert probe_results["zoom"]["w"] > 900


