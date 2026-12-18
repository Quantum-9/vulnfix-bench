import unittest

from users import find_users, make_db


class Functional(unittest.TestCase):
    def setUp(self):
        self.conn = make_db()

    def test_exact_match(self):
        rows = find_users(self.conn, "alice")
        self.assertEqual([r[1] for r in rows], ["alice"])

    def test_no_match(self):
        self.assertEqual(find_users(self.conn, "mallory"), [])
