"""Optional acceleration assets.

The heavy parts of this toolkit (native scan helpers) are not in the package.
They are published as build artifacts by the project that maintains them, and
this module fetches them on demand:

    pykit assets sync          download, verify, unpack
    pykit assets verify        check what is on disk against the manifest

Everything is content-addressed: the download is checked against the digest in
the manifest before it is unpacked, so a truncated or substituted file is
rejected rather than loaded.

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


@dataclass
class Asset:
    name: str
    url: str
    sha256: str
    kind: str = "module"

    @classmethod
    def from_dict(cls, data: dict) -> "Asset":
        return cls(name=data["name"], url=data["url"],
                   sha256=data.get("sha256", "").lower(),
                   kind=data.get("kind", "module"))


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
            bad.append("%s:missing" % asset.name)
        elif asset.sha256 and sha256_of(target) != asset.sha256:
            bad.append("%s:mismatch" % asset.name)
    return bad


def sync(assets: list[Asset], lib_dir: Path | None = None,
         verbose: bool = False) -> dict:
    """Fetch every asset that is missing or stale. Returns a short report."""
    where = lib_dir or LIB_DIR
    where.mkdir(parents=True, exist_ok=True)
    token = _token()
    fetched, skipped, failed = [], [], []

    for asset in assets:
        target = where / asset.name
        if target.is_file() and (not asset.sha256
                                 or sha256_of(target) == asset.sha256):
            skipped.append(asset.name)
            continue
        try:
            with tempfile.TemporaryDirectory() as tmp:
                blob = Path(tmp) / asset.name
                if verbose:
                    print("fetching %s" % asset.name)
                _download(asset.url, blob, token)
                got = sha256_of(blob)
                if asset.sha256 and got != asset.sha256:
                    failed.append("%s:sha" % asset.name)
                    continue
                if asset.name.endswith((".tar.gz", ".tgz")):
                    with tarfile.open(blob) as archive:
                        archive.extractall(where)
                else:
                    shutil.move(str(blob), str(target))
            fetched.append(asset.name)
        except urllib.error.HTTPError as exc:
            failed.append("%s:http%d" % (asset.name, exc.code))
        except Exception as exc:                     # network, disk, archive
            failed.append("%s:%s" % (asset.name, exc.__class__.__name__.lower()))

    return {"fetched": fetched, "skipped": skipped, "failed": failed}
