"""Link previews: fetch a page and pull out its title."""
import re

from net.client import fetch
from net.resolver import default_resolve

TITLE = re.compile(rb"<title>(.*?)</title>", re.I | re.S)


def link_preview(url: str, transport, resolve=default_resolve) -> str:
    html = fetch(url, transport, resolve)
    m = TITLE.search(html)
    return m.group(1).decode("utf-8", "replace").strip() if m else url
