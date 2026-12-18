"""Decide whether a user-supplied URL may be fetched."""
import ipaddress
import socket
from urllib.parse import urlparse


def default_resolve(host: str) -> list:
    return sorted({info[4][0] for info in socket.getaddrinfo(host, None)})


def _is_public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%")[0])
    return addr.is_global and not addr.is_multicast


def is_allowed_url(url: str, resolve=default_resolve) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        addresses = resolve(parsed.hostname)
    except OSError:
        return False
    if not addresses:
        return False
    try:
        return all(_is_public(ip) for ip in addresses)
    except ValueError:
        return False
