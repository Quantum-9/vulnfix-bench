"""A small markdown subset for user-written text."""
import html
import re

from .escape import safe_url

BOLD = re.compile(r"\*\*(.+?)\*\*")
EM = re.compile(r"\*(.+?)\*")
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def _link(m) -> str:
    text, url = m.group(1), html.unescape(m.group(2))
    target = safe_url(url)
    if target == "#":
        return text
    return f'<a href="{html.escape(target, quote=True)}">{text}</a>'


def render(text: str) -> str:
    out = html.escape(text, quote=True)
    out = BOLD.sub(r"<strong>\1</strong>", out)
    out = EM.sub(r"<em>\1</em>", out)
    out = LINK.sub(_link, out)
    return out.replace("\n", "<br>")
