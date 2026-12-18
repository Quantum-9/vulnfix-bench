"""Render a blog comment as HTML."""
from html import escape
from urllib.parse import urlparse


def render_comment(author: str, text: str, website: str = "") -> str:
    name = escape(author)
    if website and urlparse(website.strip()).scheme in ("http", "https"):
        name = f'<a href="{escape(website, quote=True)}">{name}</a>'
    return f'<div class="comment"><b>{name}</b>: <p>{escape(text)}</p></div>'
