"""Headless GTK3 + WebKit2GTK end-to-end smoke test for the Clerk Desktop-Web UI."""

from __future__ import annotations

import base64
import json
import os
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from photon_platform.clerk.config import ClerkConfig
from photon_platform.clerk.server.app import create_app

_TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAADklEQVR42mNgGAWDCgAAADAAAYaT3W4AAAAASUVORK5CYII="
)


def _build_fixture_ws(tmp_path: Path) -> tuple[ClerkConfig, Path]:
    ws = tmp_path / "PROJECTS"
    repo = ws / "geometor" / "euclid_demo"
    sibling = ws / "geometor" / "kepler_demo"
    (repo / "docsrc").mkdir(parents=True)
    (sibling / "docsrc").mkdir(parents=True)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "euclid-demo"\nversion = "0.2.0"\ndescription = "Demo"\n',
        encoding="utf-8",
    )
    (repo / "docsrc" / "conf.py").write_text("project = 'Euclid Demo'\n", encoding="utf-8")
    (repo / "docsrc" / "index.rst").write_text(
        ":layout: book\n:book_title: Euclid Demo\n\nEuclid Demo\n===========\n",
        encoding="utf-8",
    )
    (repo / "docsrc" / "0001.g1.png").write_bytes(_TINY_PNG)
    (repo / "docsrc" / "0001.g1.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" class="euclid-graphic">'
        '<circle cx="60" cy="60" r="40" class="circle" stroke="var(--geom-gold, #e8b85a)" fill="none" stroke-width="2"/>'
        "</svg>",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)

    cfg = ClerkConfig(
        projects_dir=ws,
        config_dir=tmp_path / "cfg",
        cache_dir=tmp_path / "cache",
        state_dir=tmp_path / "state",
    )
    return cfg, repo


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="Requires X11/Xvfb DISPLAY")
def test_webkit2_clerk_web_ui_end_to_end(tmp_path: Path) -> None:
    """Drive the real Clerk Web UI in WebKit2GTK routed in-process to FastAPI ASGI."""
    from photon_platform.clerk.viewer.app import load_gtk_webkit

    Gtk, _Gdk, WebKit2, GLib, Gio, _Soup = load_gtk_webkit()

    cfg, repo = _build_fixture_ws(tmp_path)
    app = create_app(cfg)

    with TestClient(app) as client:
        ctx = WebKit2.WebContext.new_ephemeral()
        sec = ctx.get_security_manager()
        sec.register_uri_scheme_as_secure("clerk")
        sec.register_uri_scheme_as_cors_enabled("clerk")

        def _handle_scheme(request: Any) -> None:
            parts = urlsplit(request.get_uri())
            target = parts.path or "/"
            if parts.query:
                target = f"{target}?{parts.query}"

            if parts.path == "/api/events":
                body = b'event: connected\ndata: {"ok": true}\n\n'
                mime = "text/event-stream"
            else:
                resp = client.get(target)
                body = resp.content
                mime = resp.headers.get("content-type", "application/octet-stream").split(";", 1)[0]

            stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(body))
            request.finish(stream, len(body), mime)

        ctx.register_uri_scheme("clerk", _handle_scheme)

        results: dict[str, Any] = {}
        win = Gtk.Window(title="Clerk Web UI Test")
        win.set_default_size(1280, 820)
        webview = WebKit2.WebView.new_with_context(ctx)
        win.add(webview)
        win.show_all()

        def _eval(js: str, cb: Any) -> None:
            def _done(wv: Any, res: Any) -> None:
                try:
                    val = wv.run_javascript_finish(res).get_js_value().to_json(0)
                    cb(json.loads(val) if val else None)
                except Exception as exc:  # noqa: BLE001
                    cb({"__error__": str(exc)})

            webview.run_javascript(js, None, _done)

        def _step1_check_dashboard() -> bool:
            _eval(
                """(() => ({
                    orgCount: document.querySelectorAll('.org-card').length,
                    kpiCount: document.querySelectorAll('.kpi-card').length,
                    text: document.body.innerText.slice(0, 300)
                }))()""",
                _after_step1,
            )
            return False

        def _after_step1(res: Any) -> None:
            if not res or res.get("orgCount", 0) < 1:
                GLib.timeout_add(150, _step1_check_dashboard)
                return
            results["dashboard"] = res
            target = str(repo / "docsrc")
            _eval(
                f"""(() => {{
                    window.location.hash = '#path=' + encodeURIComponent({json.dumps(target)});
                    setTimeout(() => document.querySelector('.mode-btn[data-mode="files"]').click(), 250);
                    return true;
                }})()""",
                lambda _: GLib.timeout_add(650, _step2_check_miller),
            )

        def _step2_check_miller() -> bool:
            _eval(
                """(() => {
                    const rows = Array.from(document.querySelectorAll('#col-current .miller-row'));
                    const svgIcons = document.querySelectorAll('#col-current .row-icon .ft-svg').length;
                    const rstRow = rows.find(r => r.textContent.includes('index.rst'));
                    const rstHasCls = Boolean(rstRow && rstRow.querySelector('.row-icon.ft-rst'));
                    if (rstRow) rstRow.click();
                    return { rowCount: rows.length, svgIcons, rstHasCls, foundRst: Boolean(rstRow) };
                })()""",
                _after_step2_rst,
            )
            return False

        def _after_step2_rst(res: Any) -> None:
            results["miller_icons"] = res
            GLib.timeout_add(450, _step2b_check_highlight)

        def _step2b_check_highlight() -> bool:
            _eval(
                """(() => {
                    const codeLines = document.querySelectorAll('#col-preview .code-line').length;
                    const hlTokens = document.querySelectorAll('#col-preview [class^="hl-"]').length;
                    const press = (key) => window.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
                    const selIdx = () => Number(document.querySelector('#col-current .miller-row.is-selected')?.dataset.idx ?? -1);
                    const total = document.querySelectorAll('#col-current .miller-row').length;

                    // Test Ranger G (bottom) + clamped j (no wrap)
                    press('G');
                    const afterG = selIdx();
                    press('j');
                    const afterJClamp = selIdx();

                    // Test Ranger gg (top) + clamped k (no wrap)
                    press('g');
                    const gChordVisible = !document.getElementById('status-chord').hidden;
                    press('g');
                    const afterGG = selIdx();
                    press('k');
                    const afterKClamp = selIdx();

                    // Test w-leader chord prompt (wd -> dashboard, wf -> files)
                    press('w');
                    const wChordVisible = !document.getElementById('status-chord').hidden;
                    press('d');
                    const isDashAfterWD = document.querySelector('.mode-btn.is-active')?.dataset.mode === 'dashboard';
                    press('w');
                    press('f');

                    return {
                        codeLines,
                        hlTokens,
                        total,
                        afterG,
                        afterJClamp,
                        gChordVisible,
                        afterGG,
                        afterKClamp,
                        wChordVisible,
                        isDashAfterWD,
                    };
                })()""",
                _after_step2b_keys,
            )
            return False

        def _after_step2b_keys(res: Any) -> None:
            results["ranger_keys"] = res
            GLib.timeout_add(400, _step2c_click_svg)

        def _step2c_click_svg() -> bool:
            _eval(
                """(() => {
                    const rows = Array.from(document.querySelectorAll('#col-current .miller-row'));
                    const svgRow = rows.find(r => r.textContent.includes('0001.g1.svg'));
                    if (svgRow) svgRow.click();
                    return { foundSvg: Boolean(svgRow) };
                })()""",
                _after_step2_click,
            )
            return False

        def _after_step2_click(res: Any) -> None:
            results["miller_click"] = res
            GLib.timeout_add(500, _step3_check_svg_shadow)

        def _step3_check_svg_shadow() -> bool:
            _eval(
                """(() => {
                    const host = document.getElementById('preview-svg-host');
                    const sr = host && host.shadowRoot;
                    return {
                        hasShadow: Boolean(sr),
                        hasSvg: Boolean(sr && sr.querySelector('svg')),
                        sheets: sr ? sr.adoptedStyleSheets.length : 0
                    };
                })()""",
                _after_step3,
            )
            return False

        def _after_step3(res: Any) -> None:
            results["svg_shadow"] = res
            _eval(
                """(() => {
                    document.querySelector('.mode-btn[data-mode="gallery"]').click();
                    return true;
                })()""",
                lambda _: GLib.timeout_add(750, _step4_check_gallery),
            )

        def _step4_check_gallery() -> bool:
            _eval(
                """(() => {
                    const tiles = document.querySelectorAll('.gallery-tile');
                    const imgs = Array.from(document.querySelectorAll('.gallery-tile-preview img'));
                    const loadedImgs = imgs.filter(i => i.complete && i.naturalWidth > 0).length;
                    const svgHosts = document.querySelectorAll('.gallery-tile-preview .svg-shadow-host').length;

                    // Test Enter toggling Grid -> Single-Image Stage, stepping with 'l', and toggling back
                    const press = (key) => window.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
                    press('Enter');
                    const stageOpen = !document.getElementById('gallery-stage').hidden && document.getElementById('gallery-grid').hidden;
                    press('l');
                    const stageCounter = document.querySelector('#gallery-stage .pill.accent')?.textContent?.trim() || '';
                    press('Enter');
                    const backToGrid = document.getElementById('gallery-stage').hidden && !document.getElementById('gallery-grid').hidden;

                    document.getElementById('btn-palette').click();
                    return { tiles: tiles.length, imgs: imgs.length, loadedImgs, svgHosts, stageOpen, stageCounter, backToGrid };
                })()""",
                _after_step4,
            )
            return False

        def _after_step4(res: Any) -> None:
            results["gallery"] = res
            GLib.timeout_add(400, _step5_check_palette)

        def _step5_check_palette() -> bool:
            _eval(
                """(() => {
                    const out = {
                        paletteVisible: !document.getElementById('palette-modal').hidden,
                        actionCount: document.querySelectorAll('.palette-row').length,
                        tabCount: document.querySelectorAll('.palette-tab').length,
                        hasInspector: Boolean(document.querySelector('#palette-inspector .palette-insp-title')),
                    };
                    // Close palette, then open Docs domain popup via ',d' chord
                    const press = (key) => window.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
                    press('Escape');
                    press(',');
                    press('d');
                    return out;
                })()""",
                _after_step5,
            )
            return False

        def _after_step5(res: Any) -> None:
            results["palette"] = res
            GLib.timeout_add(450, _step5b_check_domain_popup)

        def _step5b_check_domain_popup() -> bool:
            _eval(
                """(() => {
                    const activeTab = document.querySelector('.palette-tab.is-active')?.dataset.group || '';
                    const mnemonics = document.querySelectorAll('.palette-row .mnemonic-key').length;
                    // Select clerk.log row to verify auto-generated schema form renders 'title' input
                    const logRow = Array.from(document.querySelectorAll('.palette-row')).find(
                        (r) => r.textContent.includes('clerk.log')
                    );
                    if (logRow) logRow.click();
                    const hasTitleField = Boolean(document.querySelector('#palette-form [data-param="title"]'));
                    // Select publish.clean row to verify danger confirmation guard renders
                    const cleanRow = Array.from(document.querySelectorAll('.palette-row')).find(
                        (r) => r.textContent.includes('publish.clean')
                    );
                    if (cleanRow) cleanRow.click();
                    const hasDangerGuard = Boolean(document.getElementById('palette-danger-confirm'));
                    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
                    return { activeTab, mnemonics, hasTitleField, hasDangerGuard };
                })()""",
                _after_step5b,
            )
            return False

        def _after_step5b(res: Any) -> None:
            results["domain_popup"] = res
            _eval(
                f"""(() => {{
                    window.location.hash = '#path=' + encodeURIComponent({json.dumps(str(repo))});
                    setTimeout(() => {{
                        window.dispatchEvent(new KeyboardEvent('keydown', {{ key: ']', bubbles: true }}));
                    }}, 350);
                    return true;
                }})()""",
                lambda _: GLib.timeout_add(950, _step6_check_sibling),
            )

        def _step6_check_sibling() -> bool:
            _eval(
                """(() => ({
                    statusPath: document.getElementById('status-path')?.textContent || ''
                }))()""",
                _after_step6,
            )
            return False

        def _after_step6(res: Any) -> None:
            results["sibling"] = res
            nested = str(repo / "docsrc")
            _eval(
                f"""(() => {{
                    window.location.hash = '#path=' + encodeURIComponent({json.dumps(nested)});
                    setTimeout(() => document.querySelector('.mode-btn[data-mode="files"]').click(), 200);
                    setTimeout(() => {{
                        window.dispatchEvent(new KeyboardEvent('keydown', {{ key: '@', bubbles: true }}));
                    }}, 550);
                    return true;
                }})()""",
                lambda _: GLib.timeout_add(1150, _step7_check_repo_home),
            )

        def _step7_check_repo_home() -> bool:
            _eval(
                """(() => ({
                    statusPath: document.getElementById('status-path')?.textContent || '',
                    isDashboard: document.querySelector('.mode-btn.is-active')?.dataset.mode === 'dashboard',
                    hasSmartBar: Boolean(document.querySelector('.smart-action-bar')),
                    legacyWallCount: document.querySelectorAll('.action-chip').length,
                    hasGitStrip: Boolean(document.getElementById('sa-git-strip')),
                    saLampTotal: document.querySelectorAll('.sa-panel .sa-lamp').length,
                    saLampLit: document.querySelectorAll('.sa-panel .sa-lamp.is-on, .sa-panel .sa-lamp.is-warn').length,
                    saLampDim: document.querySelectorAll('.sa-panel .sa-lamp.is-off').length
                }))()""",
                _finish,
            )
            return False

        def _finish(res: Any) -> None:
            results["repo_home"] = res
            win.destroy()
            Gtk.main_quit()

        def _timeout_fail() -> bool:
            results["timeout"] = True
            win.destroy()
            Gtk.main_quit()
            return False

        def _on_load_changed(_wv: Any, ev: Any) -> None:
            if ev == WebKit2.LoadEvent.FINISHED:
                GLib.timeout_add(400, _step1_check_dashboard)

        webview.connect("load-changed", _on_load_changed)
        GLib.timeout_add(14000, _timeout_fail)
        webview.load_uri("clerk://local/")
        Gtk.main()

    assert not results.get("timeout"), f"Web UI test timed out: {results}"
    assert results["dashboard"]["orgCount"] == 1
    assert results["dashboard"]["kpiCount"] >= 4
    assert results["miller_icons"]["svgIcons"] == results["miller_icons"]["rowCount"]
    assert results["miller_icons"]["rstHasCls"] is True
    assert results["ranger_keys"]["codeLines"] >= 4
    assert results["ranger_keys"]["hlTokens"] >= 1
    assert results["ranger_keys"]["afterG"] == results["ranger_keys"]["total"] - 1
    assert results["ranger_keys"]["afterJClamp"] == results["ranger_keys"]["total"] - 1
    assert results["ranger_keys"]["gChordVisible"] is True
    assert results["ranger_keys"]["afterGG"] == 0
    assert results["ranger_keys"]["afterKClamp"] == 0
    assert results["ranger_keys"]["wChordVisible"] is True
    assert results["ranger_keys"]["isDashAfterWD"] is True
    assert results["miller_click"]["foundSvg"] is True
    assert results["svg_shadow"]["hasShadow"] is True
    assert results["svg_shadow"]["hasSvg"] is True
    assert results["svg_shadow"]["sheets"] >= 2
    assert results["gallery"]["tiles"] == 2
    assert results["gallery"]["loadedImgs"] >= 1
    assert results["gallery"]["svgHosts"] >= 1
    assert results["gallery"]["stageOpen"] is True
    assert results["gallery"]["stageCounter"] == "2 / 2"
    assert results["gallery"]["backToGrid"] is True
    assert results["palette"]["paletteVisible"] is True
    assert results["palette"]["actionCount"] >= 1
    assert results["palette"]["tabCount"] >= 3
    assert results["palette"]["hasInspector"] is True
    assert results["domain_popup"]["activeTab"] == "docs"
    assert results["domain_popup"]["mnemonics"] >= 1
    assert results["domain_popup"]["hasTitleField"] is True
    assert results["domain_popup"]["hasDangerGuard"] is True
    assert results["sibling"]["statusPath"].endswith("/kepler_demo")
    assert results["repo_home"]["statusPath"].endswith("/euclid_demo")
    assert results["repo_home"]["isDashboard"] is True
    assert results["repo_home"]["hasSmartBar"] is True
    assert results["repo_home"]["legacyWallCount"] == 0
    assert results["repo_home"]["hasGitStrip"] is True
    assert results["repo_home"]["saLampTotal"] >= 20
    assert results["repo_home"]["saLampLit"] >= 1
    assert results["repo_home"]["saLampDim"] >= 1
