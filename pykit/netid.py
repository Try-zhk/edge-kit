"""Stable node identity derived from the machine's public address.

The point is determinism: the same egress address always produces the same
UUID, so a client's saved config keeps working across restarts, redeploys and
container rebuilds. Nothing is stored, nothing has to be agreed with a panel.

    uuid = uuid5(NAMESPACE, "edge|" + public_ip)

uuid5 is SHA-1 based and namespaced, which gives a well-formed v5 UUID: the
version and variant nibbles are already correct, so clients that validate them
accept the value.
"""

from __future__ import annotations

import ipaddress
import uuid

# A fixed namespace for this tool. Changing it changes every UUID in the field,
# so it is part of the wire format, not an implementation detail.
NAMESPACE = uuid.UUID("6f1d1c4e-9c1a-5a5f-9f0e-71b2f3a44c10")


def _normalise(ip: str) -> str:
    """Canonical text form, so "::1" and "0:0:0:0:0:0:0:1" agree."""
    value = (ip or "").strip()
    value = value.strip("[]")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        # A hostname: hash its lower-cased form, which is stable for DNS names.
        return value.lower()


def uuid_for_ip(ip: str) -> str:
    """Return the v5 UUID for one address."""
    if not (ip or "").strip():
        raise ValueError("an address is required")
    return str(uuid.uuid5(NAMESPACE, "edge|" + _normalise(ip)))


def uuid_for_ip_prefix(ip: str, v4_bits: int = 24, v6_bits: int = 64) -> str:
    """UUID derived from the *network* rather than the exact address.

    Mobile and residential links rotate the host part constantly; hashing the
    prefix keeps the identity stable while the provider re-leases inside the
    same block.
    """
    value = (ip or "").strip().strip("[]")
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return uuid_for_ip(value)
    prefix = v4_bits if addr.version == 4 else v6_bits
    network = ipaddress.ip_network(f"{addr}/{prefix}", strict=False)
    return str(uuid.uuid5(NAMESPACE, "edge|" + str(network)))
