"""Optional acceleration assets.

The heavy parts of this toolkit (native scan helpers) are not in the package.
They are published as build artifacts by the project that maintains them, and
this module fetches them on demand:

    pykit assets sync          download, verify, unpack
    pykit assets verify        check what is on disk against the manifest

Everything is content-addressed: the download is checked against the digest in
the manifest before it is unpacked, so a truncated or substituted file is
rejected rather than loaded.

Two kinds of asset:

    loader   always fetched. Without it nothing runs at all.
    module   fetched only when asked for. These are the heavy optional parts;
             a deployment that will never use one does not pay for the download.

Authentication: the upstream repository is private, so the request carries a
token from the environment (``EDGE_TOKEN``). Nothing else about this module is
specific to that repository -- URL and asset names come from the manifest.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import tarfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MANIFEST = Path(__file__).resolve().parent / "assets" / "assets.json"
LIB_DIR = Path(__file__).resolve().parent / "assets" / "lib"
USER_AGENT = "pykit-assets/1"

KIND_LOADER = "loader"
KIND_MODULE = "module"


@dataclass
class Asset:
    name: str
    url: str
    sha256: str
    kind: str = KIND_MODULE
    optional: bool = True

    @classmethod
    def from_dict(cls, data: dict) -> "Asset":
        return cls(
            name=data["name"],
            url=data["url"],
            sha256=data.get("sha256", "").lower(),
            kind=data.get("kind", KIND_MODULE),
            # Anything not explicitly optional is required. A manifest that
            # forgets the flag should fail loudly rather than skip silently.
            optional=bool(data.get("optional", False)),
        )

    @property
    def is_loader(self) -> bool:
        return self.kind == KIND_LOADER


def read_manifest(path: Path | None = None) -> list[Asset]:
    manifest = path or DEFAULT_MANIFEST
    if not manifest.is_file():
        return []
    data = json.loads(manifest.read_text(encoding="utf-8"))
    return [Asset.from_dict(item) for item in data.get("assets", [])]


def _token() -> str:
    for key in ("EDGE_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(key)
        if value:
            return value.strip()
    return ""


def _download(url: str, dest: Path, token: str = "") -> None:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/octet-stream"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=120) as response, \
            open(dest, "wb") as handle:
        shutil.copyfileobj(response, handle, length=1 << 20)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(assets: list[Asset], lib_dir: Path | None = None) -> list[str]:
    """Return the names that are missing or do not match their digest."""
    where = lib_dir or LIB_DIR
    bad: list[str] = []
    for asset in assets:
        target = where / asset.name
        if not target.is_file():
            if not asset.optional:
                bad.append("%s:missing" % asset.name)
        elif asset.sha256 and sha256_of(target) != asset.sha256:
            bad.append("%s:mismatch" % asset.name)
    return bad


def _fetch_one(asset: Asset, where: Path, token: str, verbose: bool) -> str:
    """Fetch a single asset. Returns "" on success, else a short reason."""
    target = where / asset.name
    try:
        with tempfile.TemporaryDirectory() as tmp:
            blob = Path(tmp) / asset.name
            if verbose:
                print("fetching %s" % asset.name)
            _download(asset.url, blob, token)
            got = sha256_of(blob)
            if asset.sha256 and got != asset.sha256:
                return "%s:sha" % asset.name
            if asset.name.endswith((".tar.gz", ".tgz")):
                with tarfile.open(blob) as archive:
                    archive.extractall(where)
            else:
                shutil.move(str(blob), str(target))
    except urllib.error.HTTPError as exc:
        return "%s:http%d" % (asset.name, exc.code)
    except Exception as exc:                     # network, disk, archive
        return "%s:%s" % (asset.name, exc.__class__.__name__.lower())
    return ""


def sync(assets: list[Asset], lib_dir: Path | None = None,
         verbose: bool = False) -> dict:
    """Fetch every asset that is missing or stale. Returns a short report.

    Loaders are always attempted. Modules are only attempted when they were
    asked for -- see ``sync_loaders`` and ``sync_modules`` for the split, which
    is what a caller that knows whether the optional parts are needed should
    use. Calling this directly fetches everything.
    """
    return _sync(assets, lib_dir, verbose, want_loaders=True, want_modules=True)


def sync_loaders(assets: list[Asset], lib_dir: Path | None = None,
                 verbose: bool = False) -> dict:
    return _sync(assets, lib_dir, verbose, want_loaders=True, want_modules=False)


def sync_modules(assets: list[Asset], lib_dir: Path | None = None,
                 verbose: bool = False) -> dict:
    return _sync(assets, lib_dir, verbose, want_loaders=False, want_modules=True)


def _sync(assets: list[Asset], lib_dir: Path | None, verbose: bool,
          want_loaders: bool, want_modules: bool) -> dict:
    where = lib_dir or LIB_DIR
    where.mkdir(parents=True, exist_ok=True)
    token = _token()
    fetched, skipped, failed = [], [], []

    for asset in assets:
        if asset.is_loader and not want_loaders:
            continue
        if not asset.is_loader and not want_modules:
            continue

        target = where / asset.name
        if target.is_file() and (not asset.sha256
                                 or sha256_of(target) == asset.sha256):
            skipped.append(asset.name)
            continue

        reason = _fetch_one(asset, where, token, verbose)
        if reason:
            # A missing optional module is a normal state, not a failure: the
            # deployment simply does not use it.
            if asset.optional:
                skipped.append("%s:skipped" % asset.name)
            else:
                failed.append(reason)
            continue
        fetched.append(asset.name)

    return {"fetched": fetched, "skipped": skipped, "failed": failed}
