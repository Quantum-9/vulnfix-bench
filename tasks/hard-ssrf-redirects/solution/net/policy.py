"""Which URLs the app may request on a user's behalf."""
import ipaddress
from urllib.parse import urlparse


def _internal(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%", 1)[0])
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved
            or addr.is_multicast or addr.is_unspecified or not addr.is_global)


def is_allowed(url: str, resolve) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        ips = resolve(parsed.hostname)
    except Exception:
        return False
    if not ips:
        return False
    try:
        return not any(_internal(ip) for ip in ips)
    except ValueError:
        return False
