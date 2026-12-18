import unittest

from net import describe_host


class Functional(unittest.TestCase):
    def test_plain_host(self):
        self.assertEqual(describe_host("example.com"), "resolving example.com\n")

    def test_subdomain(self):
        self.assertEqual(describe_host("api.example.com"), "resolving api.example.com\n")
