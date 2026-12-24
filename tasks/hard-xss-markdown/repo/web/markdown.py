"""A small markdown subset for user-written text."""
import re

SCRIPT = re.compile(r"<script.*?>.*?</script>", re.S)
BOLD = re.compile(r"\*\*(.+?)\*\*")
EM = re.compile(r"\*(.+?)\*")
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def sanitize(text: str) -> str:
    return SCRIPT.sub("", text)


def render(text: str) -> str:
    out = sanitize(text)
    out = BOLD.sub(r"<strong>\1</strong>", out)
    out = EM.sub(r"<em>\1</em>", out)
    out = LINK.sub(r'<a href="\2">\1</a>', out)
    return out.replace("\n", "<br>")
