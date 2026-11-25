"""Tests for Clerk media aggregation, named focus slots, and safe filesystem ops."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from click.testing import CliRunner

from photon_platform.clerk.clerk import cli
from photon_platform.clerk.focus import clear_focus, get_focus, list_focus_slots, set_focus
from photon_platform.clerk.fs import (
    copy_paths,
    create_dir,
    create_file,
    flatten_tree,
    move_paths,
    rename_path,
    trash_paths,
)
from photon_platform.clerk.media import query_media
from photon_platform.clerk.viewer.actions import write_focus_pins


def test_media_query_kinds_presets_and_pruning(tmp_path: Path) -> None:
    """Verify recursive media discovery, Codex presets, patterns, and ignored dir pruning."""
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "ignored.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "resources" / "ed1").mkdir(parents=True)
    (tmp_path / "resources" / "ed1" / "0001.png").write_bytes(b"\x89PNG")
    (tmp_path / "resources" / "ed1" / "0001.g1.png").write_bytes(b"\x89PNG")
    (tmp_path / "resources" / "ed1" / "0001.g1.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "docsrc" / "_static" / "social").mkdir(parents=True)
    (tmp_path / "docsrc" / "_static" / "medallion.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "docsrc" / "_static" / "social" / "banner.png").write_bytes(b"\x89PNG")
    (tmp_path / "videos").mkdir()
    (tmp_path / "videos" / "clip.mp4").write_bytes(b"mp4")
    (tmp_path / "tracks").mkdir()
    (tmp_path / "tracks" / "stem.wav").write_bytes(b"wav")
    (tmp_path / "docsrc" / "index.rst").write_text("Hi\n==\n", encoding="utf-8")

    imgs = query_media(tmp_path, kind="images")
    assert imgs.total_matched == 5
    assert all(".git" not in i.rel_path for i in imgs.items)

    folios = query_media(tmp_path, kind="images", preset="folios")
    assert [i.path.name for i in folios.items] == ["0001.png"]

    plates = query_media(tmp_path, kind="images", preset="plates")
    assert [i.path.name for i in plates.items] == ["0001.g1.png", "0001.g1.svg"]

    vectors = query_media(tmp_path, kind="images", preset="vectors")
    assert {i.path.name for i in vectors.items} == {"0001.g1.svg", "medallion.svg"}

    social = query_media(tmp_path, kind="images", preset="social")
    assert [i.path.name for i in social.items] == ["banner.png"]

    meds = query_media(tmp_path, kind="images", preset="medallions")
    assert [i.path.name for i in meds.items] == ["medallion.svg"]

    vids = query_media(tmp_path, kind="videos")
    assert [i.path.name for i in vids.items] == ["clip.mp4"]

    audio = query_media(tmp_path, kind="audio")
    assert [i.path.name for i in audio.items] == ["stem.wav"]

    docs = query_media(tmp_path, kind="docs", pattern="*index*")
    assert [i.path.name for i in docs.items] == ["index.rst"]


def test_named_focus_slots_and_svxiv_v1_compat(tmp_path: Path, monkeypatch) -> None:
    """Verify multi-slot focus persistence, v1 migration, svxiv unification, and CLI."""
    focus_file = tmp_path / "state" / "focus.json"
    d1 = tmp_path / "repo_a"
    d2 = tmp_path / "repo_b"
    d1.mkdir()
    d2.mkdir()
    f1 = d1 / "plate.svg"
    f1.write_text("<svg/>", encoding="utf-8")

    # Seed legacy v1 flat payload and ensure seamless migration
    focus_file.parent.mkdir(parents=True)
    focus_file.write_text(
        json.dumps({"source": "svxiv", "primary": str(f1), "items": [str(f1)]}),
        encoding="utf-8",
    )
    migrated = get_focus("default", focus_file=focus_file)
    assert migrated is not None
    assert migrated.path == str(f1)

    # Set a second named slot without clobbering default
    set_focus(d2, note="Agent B working here", slot="agent-b", source="mcp", focus_file=focus_file)
    slots = list_focus_slots(focus_file=focus_file)
    assert set(slots.keys()) == {"default", "agent-b"}
    assert slots["agent-b"].note == "Agent B working here"

    # Calling svxiv's write_focus_pins updates default while preserving agent-b
    write_focus_pins([f1], focus_file=focus_file)
    raw = json.loads(focus_file.read_text(encoding="utf-8"))
    assert raw["primary"] == str(f1.resolve())
    assert raw["items"] == [str(f1.resolve())]
    assert "agent-b" in raw["slots"]

    assert clear_focus("agent-b", focus_file=focus_file) is True
    assert list(list_focus_slots(focus_file=focus_file).keys()) == ["default"]

    # CLI round-trip (`clerk focus set/path/show/list/clear`)
    monkeypatch.setenv("CLERK_STATE_DIR", str(tmp_path / "state"))
    runner = CliRunner()
    res_set = runner.invoke(cli, ["focus", "set", str(d2), "--slot", "euclid", "--note", "check"])
    assert res_set.exit_code == 0
    res_path = runner.invoke(cli, ["focus", "path", "--slot", "euclid"])
    assert res_path.exit_code == 0
    assert res_path.output.strip() == str(d2.resolve())
    res_media = runner.invoke(cli, ["media", "svgs", str(d1), "--json"])
    assert res_media.exit_code == 0
    assert json.loads(res_media.output)["total_matched"] == 1


def test_safe_filesystem_operations_and_flatten(tmp_path: Path) -> None:
    """Verify Ranger-parity file ops: mkdir, touch, rename, copy, move, trash, flatten."""
    res_dir = create_dir(tmp_path, "sub/nested")
    assert res_dir.ok is True
    assert (tmp_path / "sub" / "nested").is_dir()

    res_file = create_file(tmp_path / "sub" / "nested", "note.txt", content="hello")
    assert res_file.ok is True
    note = tmp_path / "sub" / "nested" / "note.txt"
    assert note.read_text(encoding="utf-8") == "hello"

    # Dry-run rename leaves file untouched
    dry = rename_path(note, "renamed.txt", dry_run=True)
    assert dry.ok is True and note.exists()

    # Real rename
    ren = rename_path(note, "renamed.txt")
    assert ren.ok is True
    renamed = tmp_path / "sub" / "nested" / "renamed.txt"
    assert renamed.is_file() and not note.exists()

    # Copy & move with conflict protection
    dest = tmp_path / "dest"
    dest.mkdir()
    cp = copy_paths([renamed], dest)
    assert cp.ok is True and (dest / "renamed.txt").is_file()

    # Second copy without overwrite refuses cleanly
    cp_dup = copy_paths([renamed], dest, overwrite=False)
    assert cp_dup.ok is False and cp_dup.errors

    # Prevent copying directory into itself
    bad_self = copy_paths([tmp_path / "sub"], tmp_path / "sub" / "nested")
    assert bad_self.ok is False

    # Move with overwrite
    mv = move_paths([renamed], dest, overwrite=True)
    assert mv.ok is True and not renamed.exists()

    # Flatten tree (skipping .git)
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: main\n", encoding="utf-8")
    flat = flatten_tree(tmp_path)
    assert [e.rel_path for e in flat] == ["dest/renamed.txt"]

    # Dry-run & mock trash command
    dry_trash = trash_paths([dest / "renamed.txt"], dry_run=True)
    assert dry_trash.ok is True and (dest / "renamed.txt").exists()

    # Use a tiny Python script as mock trash command to verify argv wiring cleanly
    mock_trash = tmp_path / "mock_trash.py"
    mock_trash.write_text(
        "import pathlib, sys\nfor p in sys.argv[1:]: pathlib.Path(p).unlink()\n",
        encoding="utf-8",
    )
    tr = trash_paths([dest / "renamed.txt"], trash_cmd=(sys.executable, str(mock_trash)))
    assert tr.ok is True and not (dest / "renamed.txt").exists()
