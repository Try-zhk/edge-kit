# PyKit

Static gallery toolkit: point it at a folder of images and it writes a
dependency-free HTML index plus a JSON manifest. Optional native helpers speed
up large libraries; they are fetched, not bundled.

## Install

```bash
pip install .
pykit build ./photos --out ./site --title "Trip 2024"
```

## Commands

| command | what it does |
|---|---|
| `pykit build <dir>` | scan for images, write `index.html` and `manifest.json` |
| `pykit assets sync` | fetch the optional acceleration pack and verify it |
| `pykit assets verify` | check what is already on disk |

## The acceleration pack

The heavy parts are built by the project that maintains them and published as
release artifacts. `pykit/assets/assets.json` lists them by URL and digest:

```json
{"assets": [{"name": "libcore.so", "url": "https://...", "sha256": "..."}]}
```

`pykit assets sync` downloads each entry, checks the digest before anything is
unpacked, and skips files that already match. Set `EDGE_TOKEN` when the
publishing project is private; nothing else in the toolkit knows about that.

Nothing here imports, links or launches those files: the toolkit only puts them
on disk where the application that owns them expects to find them.

## Layout

```
pykit/
  gallery.py      scanning, manifest, static index
  assets_sync.py  download + digest verification
  cli.py          argparse front end
  assets/         assets.json and lib/ (filled by the sync)
```
