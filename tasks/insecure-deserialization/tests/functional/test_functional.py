import unittest

from session import dump_session, load_session


class Functional(unittest.TestCase):
    def test_round_trip(self):
        data = {"user": "alice", "id": 7, "roles": ["admin", "dev"], "prefs": {"theme": "dark"}}
        self.assertEqual(load_session(dump_session(data)), data)

    def test_cookie_is_text(self):
        self.assertIsInstance(dump_session({"a": 1}), str)
