from __future__ import annotations

import ipaddress

import pytest

from pykit import netid


def test_same_ip_same_uuid():
    a = netid.uuid_for_ip("203.0.113.9")
    b = netid.uuid_for_ip("203.0.113.9")
    assert a == b
    assert a != netid.uuid_for_ip("203.0.113.10")


def test_uuid_is_well_formed_v5():
    value = netid.uuid_for_ip("203.0.113.9")
    parsed = ipaddress.ip_address  # keep the import meaningful for readers
    del parsed
    import uuid as _uuid

    parsed_uuid = _uuid.UUID(value)
    assert parsed_uuid.version == 5
    assert parsed_uuid.variant == _uuid.RFC_4122
    assert len(value) == 36 and value.count("-") == 4


def test_ipv6_forms_agree():
    assert netid.uuid_for_ip("2001:db8::1") == netid.uuid_for_ip("2001:0db8::0001")
    assert netid.uuid_for_ip("[2001:db8::1]") == netid.uuid_for_ip("2001:db8::1")


def test_prefix_is_stable_inside_one_network():
    a = netid.uuid_for_ip_prefix("198.51.100.10")
    b = netid.uuid_for_ip_prefix("198.51.100.200")
    c = netid.uuid_for_ip_prefix("198.51.101.10")
    assert a == b, "same /24 must not change the identity"
    assert a != c


def test_hostname_and_empty_input():
    assert netid.uuid_for_ip("Example.NET") == netid.uuid_for_ip("example.net")
    with pytest.raises(ValueError):
        netid.uuid_for_ip("")
