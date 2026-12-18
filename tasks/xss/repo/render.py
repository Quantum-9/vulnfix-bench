"""Render a blog comment as HTML."""


def render_comment(author: str, text: str, website: str = "") -> str:
    name = f'<a href="{website}">{author}</a>' if website else author
    return f'<div class="comment"><b>{name}</b>: <p>{text}</p></div>'
