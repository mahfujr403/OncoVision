"""Find the address a request comes from, without trusting what the caller writes."""

import ipaddress

from fastapi import Request

from app.core.config import settings


def _parse(value: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        address = ipaddress.ip_address((value or "").strip())
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def client_address(request: Request) -> str:
    """Return the caller's address, or "unknown".

    On Render, requests arrive through Cloudflare, which writes the address
    of its caller in CF-Connecting-IP. Anywhere else a caller could write that
    header, so only the connection counts. X-Forwarded-For is never read:
    a caller can fill in its first values.
    """
    from_cloudflare = request.headers.get("CF-Connecting-IP") if settings.RENDER else None
    connection = request.client.host if request.client else None
    return str(_parse(from_cloudflare) or _parse(connection) or "unknown")


def address_group(value: str | None) -> str | None:
    """Return what counts as one caller, or `None` if `value` is not an address.

    That is one IPv4 address, or one IPv6 /64 network, because a single
    connection usually owns all addresses in such a network.
    """
    address = _parse(value)
    if address is None:
        return None
    if address.version == 4:
        return str(address)
    return str(ipaddress.ip_network((int(address), 64), strict=False))
