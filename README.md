# PyKit

Static gallery toolkit. Point it at a folder of images and it writes a
dependency-free HTML index plus a JSON manifest. Large libraries can be
accelerated by an optional native pack, fetched rather than bundled.

## Install

```bash
pip install .
```

## Use

```bash
pykit build ./photos --out ./site --title "Trip 2024"
```

```
{"tiles": 214, "bytes": 812344210, "with_dimensions": 214, "out": "site"}
```

Open `site/index.html`. The page is self-contained: a responsive grid, lazy
images, no scripts, no CDN, no build step. `site/manifest.json` carries one entry
per image:

```json
[{"name": "day1/IMG_0412.jpg", "bytes": 4210112,
  "width": 3024, "height": 4032, "format": "jpg"}]
```

Dimensions are read from the file headers — PNG, JPEG, GIF and WebP (lossy,
lossless and extended). Nothing decodes pixels, so a 2000-image folder takes a
second and needs no image library. A file whose header cannot be read gets
`null` dimensions rather than a guess.

## Commands

| command | what it does |
|---|---|
| `pykit build <dir>` | scan for images, write `index.html` and `manifest.json` |
| `pykit assets sync` | fetch the loaders (the part that always runs) |
| `pykit assets sync --with-modules` | also fetch the optional modules |
| `pykit assets verify` | check what is already on disk |

## The acceleration pack

Some libraries are large enough that scanning them is worth native help. Those
helpers are built by a separate project and published as release artifacts; this
repository is where they are served from, and `pykit/assets/assets.json` lists
them by URL and digest:

```json
{"assets": [{"name": "cache-x86.bin", "url": "https://...", "sha256": "...",
             "kind": "loader", "optional": false}]}
```

Two kinds:

| `kind` | `optional` | when it is fetched |
|---|---|---|
| `loader` | `false` | always — nothing runs without it |
| `module` | `true` | only with `--with-modules`, when the deployment needs it |

A module that is not fetched is a normal state, not an error. A loader that
cannot be fetched is fatal: `pykit assets sync` exits non-zero.

The files live in `pykit/assets/lib/` and are committed here, so a clone is
self-sufficient. `pykit assets sync` still verifies each one against the digest
in the manifest and replaces a stale copy; the digests are authoritative even
though the bytes are in the tree.

Set `EDGE_TOKEN` when the publishing project is private; nothing else in the
toolkit knows about that.

## Keeping the manifest current

Do not edit the digests by hand. Refresh them from the release:

```bash
EDGE_TOKEN=... python3 tools/sync_manifest.py            # latest release
EDGE_TOKEN=... python3 tools/sync_manifest.py --dry-run  # see the diff first
```

The script refuses to write a manifest when a loader is absent from the release:
a partial manifest is a deployment that cannot start.

## Tests

```bash
python -m pytest tests -q
```

The fixtures are built from real headers with synthetic bodies, so the
repository carries no binary test data and each reader is exercised on its own
format rather than on a byte prefix that happens to match.

## Layout

```
pykit/
  gallery.py      scanning, header parsing, HTML + manifest
  assets_sync.py  download + digest verification, loader/module split
  cli.py          argparse front end
  assets/         assets.json and lib/ (the pack)
tools/
  sync_manifest.py  refresh assets.json from the release
tests/
  test_gallery.py
```
