import unittest

from fetcher import is_allowed_url

DNS = {"example.com": ["93.184.215.14"], "api.github.test": ["140.82.112.3"]}


def fake_resolve(host):
    if host in DNS:
        return DNS[host]
    raise OSError("no such host")


class Functional(unittest.TestCase):
    def test_public_https(self):
        self.assertTrue(is_allowed_url("https://example.com/page", fake_resolve))

    def test_public_http_with_port(self):
        self.assertTrue(is_allowed_url("http://api.github.test:8080/x", fake_resolve))

    def test_rejects_other_schemes(self):
        self.assertFalse(is_allowed_url("ftp://example.com/file", fake_resolve))
        self.assertFalse(is_allowed_url("file:///etc/passwd", fake_resolve))
