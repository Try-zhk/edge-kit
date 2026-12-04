from __future__ import annotations

import hashlib
import struct
import threading
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from pykit import assets_sync, gallery


# --- fixtures ------------------------------------------------------------
#
# Real headers, synthetic bodies: enough for the dimension readers to do their
# job, and small enough that the repository does not carry binary test data.
# A bare b"\x89PNG" prefix (which the first version of this test used) tells
# the reader nothing, and silently exercised none of it.

def png_bytes(width: int, height: int) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    data = struct.pack(">II", width, height) + bytes([8, 2, 0, 0, 0])
    chunk = b"IHDR" + data
    return sig + struct.pack(">I", 13) + chunk + struct.pack(
        ">I", zlib.crc32(chunk) & 0xFFFFFFFF) + b"\x00" * 64


def gif_bytes(width: int, height: int) -> bytes:
    return b"GIF89a" + struct.pack("<HH", width, height) + b"\x00" * 54


def jpeg_bytes(width: int, height: int) -> bytes:
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = (b"\xff\xc0" + struct.pack(">H", 17) + bytes([8])
           + struct.pack(">HH", height, width) + bytes([3]) + b"\x00" * 9)
    return b"\xff\xd8" + app0 + sof + b"\x00" * 64


def webp_lossy(width: int, height: int) -> bytes:
    body = (b"VP8 " + struct.pack("<I", 40)
            + b"\x00\x00\x00" + b"\x9d\x01\x2a"
            + struct.pack("<HH", width, height) + b"\x00" * 32)
    return b"RIFF" + struct.pack("<I", len(body)) + b"WEBP" + body


def _make_tree(root: Path) -> None:
    (root / "a").mkdir(parents=True)
    (root / "a" / "one.png").write_bytes(png_bytes(800, 600))
    (root / "two.jpg").write_bytes(jpeg_bytes(1920, 1080))
    (root / "three.gif").write_bytes(gif_bytes(320, 240))
    (root / "four.webp").write_bytes(webp_lossy(640, 480))
    (root / "notes.txt").write_text("not an image")


# --- dimensions ----------------------------------------------------------

def test_png_dimensions(tmp_path):
    p = tmp_path / "x.png"
    p.write_bytes(png_bytes(3024, 4032))
    assert gallery.dimensions(p) == (3024, 4032)


def test_jpeg_dimensions(tmp_path):
    p = tmp_path / "x.jpg"
    p.write_bytes(jpeg_bytes(1920, 1080))
    assert gallery.dimensions(p) == (1920, 1080)


def test_gif_dimensions(tmp_path):
    p = tmp_path / "x.gif"
    p.write_bytes(gif_bytes(640, 480))
    assert gallery.dimensions(p) == (640, 480)


def test_webp_dimensions(tmp_path):
    p = tmp_path / "x.webp"
    p.write_bytes(webp_lossy(800, 600))
    assert gallery.dimensions(p) == (800, 600)


def test_unknown_suffix_is_none(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text("hello")
    assert gallery.dimensions(p) is None


def test_truncated_header_is_none(tmp_path):
    p = tmp_path / "x.png"
    p.write_bytes(b"\x89PNG")
    assert gallery.dimensions(p) is None


def test_huffman_marker_is_not_a_frame(tmp_path):
    """0xC4 is a Huffman table; reading it as SOF reports nonsense dimensions."""
    p = tmp_path / "x.jpg"
    p.write_bytes(b"\xff\xd8\xff\xc4\x00\x04\x00\x00\xff\xd9")
    assert gallery.dimensions(p) is None


# --- build ---------------------------------------------------------------

def test_build_writes_index_and_manifest(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    out = tmp_path / "out"
    report = gallery.build(src, out, "Test")

    assert report["tiles"] == 4
    assert report["with_dimensions"] == 4

    index = (out / "index.html").read_text()
    for stem in ("one", "two", "three", "four"):
        assert stem in index
    # The dimensions and the size both belong on the card.
    assert "1920x1080" in index
    assert "KB" in index

    manifest = (out / "manifest.json").read_text()
    assert "a/one.png" in manifest and "four.webp" in manifest


def test_scan_orders_by_size(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    tiles = gallery.scan(src)
    assert tiles[0].bytes >= tiles[-1].bytes


def test_scan_skips_non_images(tmp_path):
    src = tmp_path / "src"
    _make_tree(src)
    names = [t.name for t in gallery.scan(src)]
    assert "notes.txt" not in names


def test_empty_directory_still_writes_a_page(tmp_path):
    src = tmp_path / "empty"
    src.mkdir()
    out = tmp_path / "out"
    report = gallery.build(src, out, "Empty")
    assert report["tiles"] == 0
    assert "No images found" in (out / "index.html").read_text()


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
        '{"assets": [{"name": "x.bin", "url": "http://h/x.bin",'
        ' "sha256": "abc", "kind": "loader", "optional": false}]}',
        encoding="utf-8")
    assets = assets_sync.read_manifest(manifest)
    assert [a.name for a in assets] == ["x.bin"]
    assert assets[0].is_loader
    assert assets_sync.verify(assets, tmp_path) == ["x.bin:missing"]


def test_missing_optional_module_is_not_a_failure(tmp_path):
    """A deployment that does not use the optional module is a normal state."""
    manifest = tmp_path / "assets.json"
    manifest.write_text(
        '{"assets": [{"name": "m.bin", "url": "http://h/x", "sha256": "abc",'
        ' "kind": "module", "optional": true}]}', encoding="utf-8")
    assets = assets_sync.read_manifest(manifest)
    assert assets_sync.verify(assets, tmp_path) == []


def test_sync_fetches_verifies_and_is_idempotent(tmp_path):
    payload = b"payload"
    (tmp_path / "good.bin").write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    server, base = _serve(tmp_path)
    try:
        lib = tmp_path / "lib"
        assets = [assets_sync.Asset("good.bin", base + "/good.bin", digest)]
        plot = assets_sync.sync_loaders(assets, lib_dir=lib)
        assert plot["fetched"] == ["good.bin"]
        assert (lib / "good.bin").read_bytes() == payload
        assert assets_sync.sync_loaders(assets, lib_dir=lib)["skipped"] == ["good.bin"]
        assert assets_sync.verify(assets, lib) == []

        bad = [assets_sync.Asset("bad.bin", base + "/good.bin", "0" * 64)]
        report = assets_sync.sync_loaders(bad, lib_dir=lib)
        assert report["failed"] == ["bad.bin:sha"]
        assert not (lib / "bad.bin").exists()
    finally:
        server.shutdown()
