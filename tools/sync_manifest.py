#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Refresh pykit/assets/assets.json from the upstream release.

The pack is produced and published by another project. Its release carries the
files and GitHub reports their digests; this script copies both into the
manifest so the hashes never have to be typed by hand:

    python3 tools/sync_manifest.py                  # latest release
    python3 tools/sync_manifest.py --tag latest     # explicit
    python3 tools/sync_manifest.py --dry-run

Authentication: the upstream is private, so the release metadata request needs a
token -- EDGE_TOKEN, GITHUB_TOKEN or GH_TOKEN, same precedence as assets_sync.
Without one, the script refuses rather than writing a manifest it could not
verify, because a manifest with a stale digest fails at sync time on the user's
machine and looks like a corrupt download.

Naming: the release publishes `cache-<arch>.bin` (loader) and
`fetch-<arch>.bin` (optional module). Those names are the contract with
assets_sync; a rename upstream has to be reflected here, not worked around.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_MANIFEST = HERE.parent / "pykit" / "assets" / "assets.json"

REPO = "Try-zhk/python-nodejs-z-new"
API = "https://api.github.com"
DOWNLOAD = "https://github.com/%s/releases/download" % REPO

# Which published files make up the pack, and how each one is used.
LAYOUT = {
    "cache-x86.bin": {"kind": "loader", "optional": False},
    "cache-arm.bin": {"kind": "loader", "optional": False},
    "fetch-x86.bin": {"kind": "module", "optional": True},
    "fetch-arm.bin": {"kind": "module", "optional": True},
}


def token() -> str:
    for key in ("EDGE_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return ""


def api_get(url: str, tok: str) -> dict:
    headers = {
        "User-Agent": "pykit-manifest/1",
        "Accept": "application/vnd.github+json",
    }
    if tok:
        headers["Authorization"] = "Bearer " + tok
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_release(tag: str, tok: str) -> dict:
    if tag:
        return api_get("%s/repos/%s/releases/tags/%s" % (API, REPO, tag), tok)
    return api_get("%s/repos/%s/releases/latest" % (API, REPO), tok)


def build_manifest(release: dict) -> dict:
    assets = {item["name"]: item for item in release.get("assets", [])}

    entries = []
    missing = []
    for name, meta in LAYOUT.items():
        item = assets.get(name)
        if item is None:
            missing.append(name)
            continue
        digest = item.get("digest", "")
        # GitHub returns "sha256:<hex>"; older responses omit it entirely, and
        # a manifest without a usable digest cannot be verified on the user's
        # machine, so that is treated as missing rather than written empty.
        if not digest.startswith("sha256:"):
            missing.append(name + ":nodigest")
            continue
        entries.append({
            "name": name,
            "url": "%s/%s/%s" % (DOWNLOAD, release["tag_name"], name),
            "sha256": digest.split(":", 1)[1].lower(),
            "kind": meta["kind"],
            "optional": meta["optional"],
        })

    return {"assets": entries, "_missing": missing, "_tag": release["tag_name"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="", help="release tag, default: latest")
    ap.add_argument("--out", default=str(DEFAULT_MANIFEST))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    tok = token()
    if not tok:
        print("no token: set EDGE_TOKEN (the upstream release is private)",
              file=sys.stderr)
        return 2

    try:
        release = fetch_release(args.tag, tok)
    except urllib.error.HTTPError as exc:
        print("release lookup failed: HTTP %d" % exc.code, file=sys.stderr)
        return 1

    manifest = build_manifest(release)
    missing = manifest.pop("_missing")
    tag = manifest.pop("_tag")

    if missing:
        # Refuse to write a partial manifest: a loader left out of it means a
        # deployment that cannot start, and the failure would surface far from
        # its cause.
        print("release %s is missing %s" % (tag, ", ".join(missing)),
              file=sys.stderr)
        return 1

    text = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    if args.dry_run:
        print(text)
        return 0

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print("wrote %s (%d assets, tag %s)" % (out, len(manifest["assets"]), tag))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
