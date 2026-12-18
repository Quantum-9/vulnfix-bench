"""Pick a safe post-login redirect target."""


def safe_next(next_url: str) -> str:
    if next_url and next_url.startswith("/"):
        return next_url
    return "/"
