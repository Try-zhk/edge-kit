# PyKit

Static gallery toolkit: point it at a folder of images and it writes a
dependency-free HTML index plus a JSON manifest. Optional native helpers
accelerate the scan on large libraries.

## Install

```bash
pip install .
pykit build ./photos --out ./site --title "Trip 2024"
```

## Commands

| command | what it does |
|---|---|
| `pykit build <dir>` | scan for images, write `index.html` and `manifest.json` |
| `pykit id` | print the stable identifier for this machine's egress address |
| `pykit serve` | start the background helpers used by the viewer |

`pykit id` is deterministic: the same address always yields the same UUID, so a
bookmarked viewer keeps its cache across restarts. `--prefix` hashes the network
prefix instead of the exact address, which is what you want behind a link that
re-addresses frequently.

## Layout

```
pykit/
  gallery.py     scanning, manifest, static index
  netid.py       address -> UUID (v5, namespaced)
  runtime.py     native helper loading
  cli.py         argparse front end
  assets/lib/    libcore.so, libtunnel.so (built by CI, not committed)
  assets/samples small sample tree for the tests
```

The two shared objects are built from separate Go modules in this repository and
in the runtime repository, so their dependency trees never merge.
