"""A small HTTP client that follows redirects.

`transport(method, url, body)` performs one request and returns
(status, headers, body); production passes a real one, tests pass a fake.
"""
from urllib.parse import urljoin

from .policy import is_allowed
from .resolver import default_resolve

MAX_REDIRECTS = 5


def fetch(url: str, transport, resolve=default_resolve) -> bytes:
    if not is_allowed(url, resolve):
        raise PermissionError(url)
    for _ in range(MAX_REDIRECTS + 1):
        status, headers, body = transport("GET", url, None)
        if status in (301, 302, 303, 307, 308) and "location" in headers:
            url = urljoin(url, headers["location"])
            if not is_allowed(url, resolve):
                raise PermissionError(url)
            continue
        return body
    raise RuntimeError("too many redirects")
