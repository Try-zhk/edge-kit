from __future__ import annotations

import hashlib
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from pykit import assets_sync, gallery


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
    manifest = (out / "manifest.json").read_text()
    assert "a/one.png" in manifest and "two.jpg" in manifest


def test_scan_orders_by_size(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    tiles = gallery.scan(src)
    assert tiles[0].bytes >= tiles[-1].bytes


# --- asset sync ----------------------------------------------------------

class _Handler(BaseHTTPRequestHandler):
    root: Path = Path(".")

    def do_GET(self):                                   # noqa: N802
        name = self.path.lstrip("/")
        payload = (self.root / name).read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args):
        pass


def _serve(root: Path):
    handler = type("Handler", (_Handler,), {"root": root})
    server = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, "http://127.0.0.1:%d" % server.server_address[1]


def test_manifest_is_read(tmp_path):
    manifest = tmp_path / "assets.json"
    manifest.write_text(
        '{"assets": [{"name": "x.so", "url": "http://h/x.so", "sha256": "abc"}]}',
        encoding="utf-8")
    assets = assets_sync.read_manifest(manifest)
    assert [a.name for a in assets] == ["x.so"]
    assert assets_sync.verify(assets, tmp_path) == ["x.so:missing"]


def test_sync_fetches_verifies_and_is_idempotent(tmp_path):
    payload = b"payload"
    (tmp_path / "good.so").write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    server, base = _serve(tmp_path)
    try:
        lib = tmp_path / "lib"
        assets = [assets_sync.Asset("good.so", base + "/good.so", digest)]
        assert assets_sync.sync(assets, lib_dir=lib)["fetched"] == ["good.so"]
        assert (lib / "good.so").read_bytes() == payload
        assert assets_sync.sync(assets, lib_dir=lib)["skipped"] == ["good.so"]
        assert assets_sync.verify(assets, lib) == []

        bad = [assets_sync.Asset("bad.so", base + "/good.so", "0" * 64)]
        report = assets_sync.sync(bad, lib_dir=lib)
        assert report["failed"] == ["bad.so:sha"]
        assert not (lib / "bad.so").exists()
    finally:
        server.shutdown()
