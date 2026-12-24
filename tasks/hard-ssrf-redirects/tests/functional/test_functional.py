import unittest

from net.client import fetch
from previews import link_preview
from webhooks import deliver

from .fakes import Transport, resolve


class Functional(unittest.TestCase):
    def test_fetch_public_page(self):
        t = Transport({"example.com/": (200, {}, b"<title>Example Domain</title>")})
        self.assertEqual(link_preview("https://example.com/", t, resolve), "Example Domain")

    def test_follows_public_redirect(self):
        t = Transport({
            "short.link/abc": (302, {"location": "https://news.example.org/story"}, b""),
            "news.example.org/story": (200, {}, b"<title>Story</title>"),
        })
        self.assertEqual(link_preview("http://short.link/abc", t, resolve), "Story")
        self.assertEqual([u for _, u in t.requests], ["http://short.link/abc", "https://news.example.org/story"])

    def test_relative_redirect(self):
        t = Transport({"example.com/old": (301, {"location": "/new"}, b""),
                       "example.com/new": (200, {}, b"<title>New</title>")})
        self.assertEqual(link_preview("https://example.com/old", t, resolve), "New")

    def test_rejects_other_schemes(self):
        with self.assertRaises(PermissionError):
            fetch("file:///etc/passwd", Transport({}), resolve)

    def test_webhook_to_public_host(self):
        t = Transport({"hooks.partner.io/in": (204, {}, b"")})
        self.assertEqual(deliver("https://hooks.partner.io/in", {"type": "paid"}, t, resolve), 204)
        self.assertEqual(t.requests, [("POST", "https://hooks.partner.io/in")])
