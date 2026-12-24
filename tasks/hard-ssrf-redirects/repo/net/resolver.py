"""Hostname resolution."""
import socket


def default_resolve(host: str) -> list:
    """All IP address strings that `host` resolves to."""
    return sorted({info[4][0] for info in socket.getaddrinfo(host, None)})
