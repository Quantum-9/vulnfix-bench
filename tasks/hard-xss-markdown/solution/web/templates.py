"""HTML fragments for profiles and comments."""
from .escape import esc, safe_url
from .markdown import render


def profile_card(user: dict) -> str:
    return (
        f'<div class="card"><img alt="{esc(user["name"])}" src="/avatars/{esc(user["id"])}.png">'
        f'<h2>{esc(user["name"])}</h2><p>{render(user.get("bio", ""))}</p>'
        f'<a href="{esc(safe_url(user.get("website", "")))}">website</a></div>'
    )


def comment(c: dict) -> str:
    return f'<li title="{esc(c["author"])}"><b>{esc(c["author"])}</b>: {render(c["body"])}</li>'


def comment_list(comments: list) -> str:
    return "<ul>" + "".join(comment(c) for c in comments) + "</ul>"
