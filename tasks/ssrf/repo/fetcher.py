"""Decide whether a user-supplied URL may be fetched."""
import socket
from urllib.parse import urlparse


def default_resolve(host: str) -> list:
    return sorted({info[4][0] for info in socket.getaddrinfo(host, None)})


def is_allowed_url(url: str, resolve=default_resolve) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    if not parsed.hostname or parsed.hostname == "localhost":
        return False
    return True
