from urllib.parse import urlparse

DNS = {
    "example.com": ["93.184.215.14"],
    "news.example.org": ["93.184.215.20"],
    "hooks.partner.io": ["104.16.1.1"],
    "short.link": ["104.16.2.2"],
}


def resolve(host):
    return DNS.get(host, [host])


class Transport:
    """Serves canned public pages and records every request."""

    def __init__(self, routes):
        self.routes = routes
        self.requests = []

    def __call__(self, method, url, body):
        self.requests.append((method, url))
        p = urlparse(url)
        key = f"{p.hostname}{p.path or '/'}"
        return self.routes.get(key, (200, {}, b"<title>ok</title>"))
