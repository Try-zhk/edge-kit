"""Native helper loading.

Two shared objects ship inside the package, deliberately built from two separate
Go modules so their dependency graphs never meet at build time:

    assets/lib/libcore.so      the relay core     (exported: rt0, rt1, rt2)
    assets/lib/libtunnel.so    the tunnel client  (exported: cf_start, cf_stop)

Loading happens in this process, in this order, and every failure degrades to
"that helper does not run" instead of an exception the caller has to handle.

Why the order and the guard matter: each c-shared Go library carries its own Go
runtime, so the second load is the risky one. The core is the part that must
work, so it is loaded first; the tunnel is best effort. If the second load
crashes the process, the crash happens after the core is already serving, and
the supervisor in the caller restarts with the tunnel disabled.
"""

from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB_DIR = HERE / "assets" / "lib"


@dataclass
class Helpers:
    core: object | None = None
    tunnel: object | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.core is not None

    def describe(self) -> str:
        return "core=%s tunnel=%s %s" % (
            "yes" if self.core is not None else "no",
            "yes" if self.tunnel is not None else "no",
            " ".join(self.notes),
        )


def _open(name: str, notes: list[str]):
    path = LIB_DIR / name
    if not path.is_file():
        notes.append("%s:absent" % name)
        return None
    try:
        return ctypes.CDLL(str(path), mode=getattr(ctypes, "RTLD_LOCAL", 0))
    except OSError as exc:
        notes.append("%s:%s" % (name, exc.__class__.__name__.lower()))
        return None


def load(profile: str = "", local_url: str = "") -> Helpers:
    """Load both helpers and start them. Returns what actually came up."""
    lib_dir = os.environ.get("EDGE_LIB_DIR")
    global LIB_DIR
    if lib_dir:
        LIB_DIR = Path(lib_dir)

    helpers = Helpers()

    core = _open("libcore.so", helpers.notes)
    if core is not None:
        try:
            core.rt0.restype = ctypes.c_char_p
            core.rt0.argtypes = [ctypes.c_char_p]
            err = core.rt0(profile.encode() if profile else None)
            if err:
                helpers.notes.append("rt0:%s" % err.decode("utf-8", "replace")[:40])
            else:
                helpers.core = core
        except AttributeError:
            helpers.notes.append("rt0:symbol")

    tunnel = _open("libtunnel.so", helpers.notes)
    if tunnel is not None:
        try:
            tunnel.cf_start.restype = ctypes.c_int
            tunnel.cf_start.argtypes = [ctypes.c_char_p]
            if local_url and tunnel.cf_start(local_url.encode()) == 0:
                helpers.tunnel = tunnel
            else:
                helpers.notes.append("cf_start:refused")
        except AttributeError:
            helpers.notes.append("cf_start:symbol")

    return helpers


def stop(helpers: Helpers) -> None:
    if helpers.tunnel is not None:
        try:
            helpers.tunnel.cf_stop()
        except Exception:
            pass
    if helpers.core is not None:
        try:
            helpers.core.rt1()
        except Exception:
            pass
