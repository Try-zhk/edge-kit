"""Command line entry point.

The visible surface is a gallery generator plus a small asset manager: the heavy
native helpers are fetched from the project that builds them, not shipped here.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import assets_sync, gallery


def cmd_build(args: argparse.Namespace) -> int:
    report = gallery.build(Path(args.src), Path(args.out), args.title)
    print(json.dumps(report))
    return 0


def cmd_assets_sync(args: argparse.Namespace) -> int:
    manifest = Path(args.manifest) if args.manifest else None
    assets = assets_sync.read_manifest(manifest)
    if not assets:
        print("no assets declared", file=sys.stderr)
        return 2

    # Loaders are what runs at all; modules are the optional parts. A caller
    # that already knows it will not use one of them skips the download.
    loaders = [a for a in assets if a.is_loader]
    modules = [a for a in assets if not a.is_loader]

    report = assets_sync.sync_loaders(loaders, verbose=args.verbose)
    if args.with_modules and modules:
        extra = assets_sync.sync_modules(modules, verbose=args.verbose)
        for key in ("fetched", "skipped", "failed"):
            report[key].extend(extra[key])
    elif modules:
        report["skipped"].extend("%s:not-requested" % a.name for a in modules)

    print(json.dumps(report))
    return 1 if report["failed"] else 0


def cmd_assets_verify(args: argparse.Namespace) -> int:
    manifest = Path(args.manifest) if args.manifest else None
    assets = assets_sync.read_manifest(manifest)
    bad = assets_sync.verify(assets)
    if bad:
        print(json.dumps({"bad": bad}))
        return 1
    print(json.dumps({"ok": len(assets)}))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pykit", description="static gallery toolkit")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_build = sub.add_parser("build", help="generate a static gallery")
    p_build.add_argument("src")
    p_build.add_argument("--out", default="site")
    p_build.add_argument("--title", default="Gallery")
    p_build.set_defaults(func=cmd_build)

    p_assets = sub.add_parser("assets", help="optional native acceleration pack")
    assets_sub = p_assets.add_subparsers(dest="action", required=True)

    p_sync = assets_sub.add_parser("sync", help="fetch and verify the pack")
    p_sync.add_argument("--manifest", default="")
    p_sync.add_argument("--with-modules", action="store_true",
                        help="also fetch the optional modules, not just the loaders")
    p_sync.add_argument("--verbose", action="store_true")
    p_sync.set_defaults(func=cmd_assets_sync)

    p_verify = assets_sub.add_parser("verify", help="check the pack on disk")
    p_verify.add_argument("--manifest", default="")
    p_verify.set_defaults(func=cmd_assets_verify)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
