import unittest

from tokens import sign, verify

KEY = b"server-secret"


class Functional(unittest.TestCase):
    def test_round_trip(self):
        token = sign({"user": "alice", "admin": False}, KEY)
        self.assertEqual(verify(token, KEY), {"user": "alice", "admin": False})

    def test_wrong_key(self):
        token = sign({"user": "alice"}, KEY)
        with self.assertRaises(ValueError):
            verify(token, b"other-key")
