"""Pick a safe post-login redirect target."""
from urllib.parse import urlparse


def safe_next(next_url: str) -> str:
    if not next_url or not next_url.startswith("/"):
        return "/"
    if any(ord(ch) < 32 or ch == "\\" for ch in next_url):
        return "/"
    if next_url.startswith("//") or urlparse(next_url).netloc:
        return "/"
    return next_url
