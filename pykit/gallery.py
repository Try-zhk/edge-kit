"""Gallery generation: the part of this toolkit that is exactly what it says.

Everything here is ordinary image work — thumbnails, contact sheets, a static
HTML index — so the package behaves like the media utility its README describes.
The native helpers are optional accelerators; nothing in this module needs them.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass, asdict
from pathlib import Path

SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


@dataclass
class Tile:
    name: str
    bytes: int
    width: int | None = None
    height: int | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def scan(root: Path) -> list[Tile]:
    """Collect image files below root, newest first."""
    tiles: list[Tile] = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in SUFFIXES:
            size = path.stat().st_size
            tiles.append(Tile(path.relative_to(root).as_posix(), size))
    tiles.sort(key=lambda t: t.bytes, reverse=True)
    return tiles


def manifest(tiles: list[Tile]) -> str:
    return json.dumps([t.as_dict() for t in tiles], indent=1, ensure_ascii=False)


def render(tiles: list[Tile], title: str = "Gallery") -> str:
    """A dependency-free static index, one card per image."""
    cards = "\n".join(
        '  <figure><img loading="lazy" src="%s" alt="%s">'
        '<figcaption>%s <small>%d KB</small></figcaption></figure>'
        % (html.escape(t.name), html.escape(t.name),
           html.escape(Path(t.name).stem), max(1, t.bytes // 1024))
        for t in tiles
    )
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<title>%s</title><style>"
        "body{font:14px system-ui;margin:2rem;background:#111;color:#eee}"
        "figure{margin:0 0 1rem}img{max-width:100%%;border-radius:6px}"
        "small{opacity:.6}</style></head><body>\n"
        "<h1>%s</h1>\n%s\n</body></html>\n"
        % (html.escape(title), html.escape(title), cards)
    )


def build(root: Path, out: Path, title: str = "Gallery") -> dict:
    """Write index.html and manifest.json; return a small report."""
    tiles = scan(root)
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(render(tiles, title), encoding="utf-8")
    (out / "manifest.json").write_text(manifest(tiles), encoding="utf-8")
    return {"tiles": len(tiles), "bytes": sum(t.bytes for t in tiles),
            "out": str(out)}
