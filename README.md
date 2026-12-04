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
| `pykit assets sync` | fetch the loaders (the part that always runs) |
| `pykit assets sync --with-modules` | also fetch the optional modules |
| `pykit assets verify` | check what is already on disk |

## The acceleration pack

The heavy parts are built by the project that maintains them and published as
release artifacts. Nothing in this repository is built from source and nothing
here is committed: `pykit/assets/lib/` is empty in git and filled at runtime.

`pykit/assets/assets.json` lists them by URL and digest:

```json
{"assets": [{"name": "cache-x86.bin", "url": "https://...", "sha256": "...",
             "kind": "loader", "optional": false}]}
```

Two kinds:

| `kind` | `optional` | when it is fetched |
|---|---|---|
| `loader` | `false` | always -- nothing runs without it |
| `module` | `true` | only with `--with-modules`, when the deployment needs it |

A module that is not fetched is a normal state, not an error. A loader that
cannot be fetched is fatal: `pykit assets sync` exits non-zero.

`pykit assets sync` downloads each entry, checks the digest before anything is
unpacked, and skips files that already match. Set `EDGE_TOKEN` when the
publishing project is private; nothing else in the toolkit knows about that.

Nothing here imports, links or launches those files: the toolkit only puts them
on disk where the application that owns them expects to find them.

## Keeping the manifest current

The digests in `assets.json` come from the upstream release, not from this
repository. Do not edit them by hand -- refresh them:

```bash
EDGE_TOKEN=... python3 tools/sync_manifest.py            # latest release
EDGE_TOKEN=... python3 tools/sync_manifest.py --dry-run  # see the diff first
```

The script refuses to write a manifest when a loader is absent from the release:
a partial manifest is a deployment that cannot start.

## Layout

```
pykit/
  gallery.py      scanning, manifest, static index
  assets_sync.py  download + digest verification, loader/module split
  cli.py          argparse front end
  assets/         assets.json and lib/ (empty in git, filled by the sync)
tools/
  sync_manifest.py  refresh assets.json from the upstream release
```
