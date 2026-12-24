"""HTML escaping helpers."""
import html
from urllib.parse import urlparse

SAFE_SCHEMES = {"http", "https", "mailto"}


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def safe_url(url: str) -> str:
    """The URL if it is http(s), mailto or site-relative; otherwise '#'."""
    url = str(url).strip()
    if url.startswith("/") and not url.startswith("//"):
        return url
    scheme = urlparse(url).scheme.lower()
    return url if scheme in SAFE_SCHEMES else "#"
