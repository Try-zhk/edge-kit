"""Gallery generation: the part of this toolkit that is exactly what it says.

Everything here is ordinary image work -- dimensions, a static HTML index, a
JSON manifest -- so the package behaves like the media utility its README
describes. The native helpers are optional accelerators; nothing in this module
needs them, and nothing here decodes pixel data.

Dimensions are read from the headers. A full decode would need Pillow, and
pulling an image library in to learn that a JPEG is 3024x4032 is not a trade
this toolkit makes: the header carries the answer for every format listed below.
"""

from __future__ import annotations

import html
import json
import struct
from dataclasses import dataclass, asdict
from pathlib import Path

SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


@dataclass
class Tile:
    name: str
    bytes: int
    width: int | None = None
    height: int | None = None
    format: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# header readers
#
# Each returns (width, height) or None. None is a normal answer: a truncated
# file, a format this reader does not know, or a progressive JPEG whose frame
# header sits further in than the first kilobyte. A missing dimension is left
# empty in the manifest rather than guessed at.
# ---------------------------------------------------------------------------

def _png(head: bytes) -> tuple[int, int] | None:
    # 8-byte signature, then a chunk: length(4) type(4) data...
    # IHDR is required to be first, and its data starts with two big-endian u32.
    if len(head) < 24 or head[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", head[16:24])


def _gif(head: bytes) -> tuple[int, int] | None:
    # "GIF87a"/"GIF89a" then logical screen width/height as little-endian u16.
    if len(head) < 10:
        return None
    return struct.unpack("<HH", head[6:10])


def _webp(head: bytes) -> tuple[int, int] | None:
    if len(head) < 30 or head[0:4] != b"RIFF" or head[8:12] != b"WEBP":
        return None
    chunk = head[12:16]
    if chunk == b"VP8 ":  # lossy
        # 3-byte frame tag, 3-byte sync code, then 14-bit dimensions.
        if head[23:26] != b"\x9d\x01\x2a":
            return None
        w, h = struct.unpack("<HH", head[26:30])
        return w & 0x3FFF, h & 0x3FFF
    if chunk == b"VP8L":  # lossless
        if head[20] != 0x2F:
            return None
        bits = int.from_bytes(head[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8X":  # extended
        w = int.from_bytes(head[24:27], "little") + 1
        h = int.from_bytes(head[27:30], "little") + 1
        return w, h
    return None


def _jpeg(head: bytes) -> tuple[int, int] | None:
    """Walk the marker chain to the first start-of-frame.

    A JPEG is a sequence of segments, each introduced by 0xFF and a marker byte.
    SOF0..SOF15 carry the dimensions, except C4 (Huffman table), C8 (reserved)
    and CC (arithmetic coding table), which reuse those numbers for other things.
    """
    if len(head) < 4 or head[0:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(head):
        if head[i] != 0xFF:
            i += 1
            continue
        marker = head[i + 1]
        # Fill bytes: several 0xFF in a row are legal padding.
        if marker == 0xFF:
            i += 1
            continue
        # Standalone markers carry no length.
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
            i += 2
            continue
        seg_len = struct.unpack(">H", head[i + 2:i + 4])[0]
        if seg_len < 2:
            return None
        is_sof = 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC)
        if is_sof:
            if i + 9 > len(head):
                return None
            h, w = struct.unpack(">HH", head[i + 5:i + 9])
            return w, h
        i += 2 + seg_len
    return None


READERS = {
    ".png": _png,
    ".gif": _gif,
    ".webp": _webp,
    ".jpg": _jpeg,
    ".jpeg": _jpeg,
}


def dimensions(path: Path) -> tuple[int, int] | None:
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        return None
    try:
        with open(path, "rb") as handle:
            head = handle.read(4096)
    except OSError:
        return None
    try:
        return reader(head)
    except (struct.error, IndexError):
        return None


# ---------------------------------------------------------------------------
# scan / render
# ---------------------------------------------------------------------------

def scan(root: Path) -> list[Tile]:
    """Collect image files below root, largest first."""
    tiles: list[Tile] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUFFIXES:
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        dim = dimensions(path)
        tiles.append(Tile(
            name=path.relative_to(root).as_posix(),
            bytes=size,
            width=dim[0] if dim else None,
            height=dim[1] if dim else None,
            format=path.suffix.lower().lstrip("."),
        ))
    tiles.sort(key=lambda t: (-t.bytes, t.name))
    return tiles


def manifest(tiles: list[Tile]) -> str:
    return json.dumps([t.as_dict() for t in tiles], indent=1, ensure_ascii=False)


def _caption(t: Tile) -> str:
    """Name, then the facts that make a card useful: size and pixel count."""
    parts = [html.escape(Path(t.name).stem)]
    if t.width and t.height:
        parts.append("%dx%d" % (t.width, t.height))
    parts.append("%d KB" % max(1, t.bytes // 1024))
    return " <small>%s</small>" % " &middot; ".join(parts[1:])


def render(tiles: list[Tile], title: str = "Gallery") -> str:
    """A dependency-free static index, one card per image."""
    if tiles:
        cards = "\n".join(
            '  <figure><a href="%s"><img loading="lazy" src="%s" alt="%s"></a>'
            "<figcaption>%s%s</figcaption></figure>"
            % (html.escape(t.name), html.escape(t.name),
               html.escape(Path(t.name).stem),
               html.escape(Path(t.name).stem), _caption(t))
            for t in tiles
        )
    else:
        cards = '  <p class="empty">No images found.</p>'

    total = sum(t.bytes for t in tiles)
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>%s</title><style>"
        "body{font:14px system-ui;margin:2rem;background:#111;color:#eee}"
        "h1{font-weight:600;margin:0 0 .25rem}"
        ".meta{opacity:.6;margin:0 0 2rem}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:1rem}"
        "figure{margin:0}img{max-width:100%%;border-radius:6px;display:block}"
        "figcaption{margin-top:.375rem;font-size:13px}"
        "figcaption small{opacity:.6}"
        ".empty{opacity:.6}"
        "</style></head><body>\n"
        '<h1>%s</h1>\n<p class="meta">%d images &middot; %.1f MB</p>\n'
        '<div class="grid">\n%s\n</div>\n</body></html>\n'
        % (html.escape(title), html.escape(title), len(tiles),
           total / (1024.0 * 1024.0), cards)
    )


def build(root: Path, out: Path, title: str = "Gallery") -> dict:
    """Write index.html and manifest.json; return a small report."""
    tiles = scan(root)
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(render(tiles, title), encoding="utf-8")
    (out / "manifest.json").write_text(manifest(tiles), encoding="utf-8")
    measured = sum(1 for t in tiles if t.width)
    return {"tiles": len(tiles), "bytes": sum(t.bytes for t in tiles),
            "with_dimensions": measured, "out": str(out)}
