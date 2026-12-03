"""Command line entry point.

The visible surface is a gallery generator; the helpers are started by the
"serve" subcommand, which the README describes as "run the thumbnailer in the
background while the site is up".
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import urllib.request
from pathlib import Path

from . import gallery, netid, runtime


def public_ip(timeout: float = 3.0) -> str:
    """Ask the network what address it sees; fall back to the socket address."""
    for url in ("https://api.ipify.org", "https://ipv4.icanhazip.com"):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                value = resp.read().decode().strip()
            if value:
                return value
        except Exception:
            continue
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("198.41.192.1", 7844))
        return probe.getsockname()[0]
    except Exception:
        return ""


def cmd_id(args: argparse.Namespace) -> int:
    ip = args.ip or public_ip()
    if not ip:
        print("no address available", file=sys.stderr)
        return 2
    if args.prefix:
        value = netid.uuid_for_ip_prefix(ip)
    else:
        value = netid.uuid_for_ip(ip)
    if args.json:
        print(json.dumps({"ip": ip, "uuid": value}))
    else:
        print(value)
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    report = gallery.build(Path(args.src), Path(args.out), args.title)
    print(json.dumps(report))
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    ip = args.ip or public_ip()
    profile = json.dumps({"uuid": netid.uuid_for_ip(ip)}) if ip else ""
    helpers = runtime.load(profile=profile, local_url=args.local_url)
    print(helpers.describe())
    if not helpers.ok:
        return 1
    try:
        runtime.stop(helpers) if args.oneshot else input()
    except (EOFError, KeyboardInterrupt):
        pass
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pykit", description="static gallery toolkit")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_id = sub.add_parser("id", help="print the stable identifier for this address")
    p_id.add_argument("--ip", default="")
    p_id.add_argument("--prefix", action="store_true", help="hash the network prefix")
    p_id.add_argument("--json", action="store_true")
    p_id.set_defaults(func=cmd_id)

    p_build = sub.add_parser("build", help="generate a static gallery")
    p_build.add_argument("src")
    p_build.add_argument("--out", default="site")
    p_build.add_argument("--title", default="Gallery")
    p_build.set_defaults(func=cmd_build)

    p_serve = sub.add_parser("serve", help="start the background helpers")
    p_serve.add_argument("--local-url", default="")
    p_serve.add_argument("--ip", default="")
    p_serve.add_argument("--oneshot", action="store_true")
    p_serve.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
