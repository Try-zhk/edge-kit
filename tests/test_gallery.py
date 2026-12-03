from __future__ import annotations

import json
from pathlib import Path

from pykit import gallery, runtime


def _make_tree(root: Path) -> None:
    (root / "a").mkdir(parents=True)
    (root / "a" / "one.png").write_bytes(b"\x89PNG" + b"0" * 200)
    (root / "two.jpg").write_bytes(b"\xff\xd8" + b"0" * 4000)
    (root / "notes.txt").write_text("not an image")


def test_build_writes_index_and_manifest(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out"
    report = gallery.build(src, out, "Test")

    assert report["tiles"] == 2
    index = (out / "index.html").read_text()
    assert "one" in index and "two" in index
    manifest = json.loads((out / "manifest.json").read_text())
    assert {t["name"] for t in manifest} == {"a/one.png", "two.jpg"}


def test_scan_orders_by_size(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    tiles = gallery.scan(src)
    assert tiles[0].bytes >= tiles[-1].bytes


def test_runtime_degrades_without_libraries(tmp_path, monkeypatch):
    # No .so present: load must report it, not raise.
    monkeypatch.setenv("EDGE_LIB_DIR", str(tmp_path / "missing"))
    helpers = runtime.load()
    assert helpers.ok is False
    assert "libcore.so:absent" in " ".join(helpers.notes)
    assert "core=no" in helpers.describe()
