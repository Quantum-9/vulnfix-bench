import unittest

from redirects import safe_next


class Functional(unittest.TestCase):
    def test_same_site_path(self):
        self.assertEqual(safe_next("/dashboard?tab=billing"), "/dashboard?tab=billing")

    def test_empty(self):
        self.assertEqual(safe_next(""), "/")

    def test_absolute_url_rejected(self):
        self.assertEqual(safe_next("https://evil.com/"), "/")
