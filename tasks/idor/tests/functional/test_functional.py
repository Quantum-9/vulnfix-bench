import unittest

from invoices import User, get_invoice, make_store


class Functional(unittest.TestCase):
    def test_own_invoice(self):
        self.assertEqual(get_invoice(make_store(), User("alice"), "inv-1")["amount"], 120)

    def test_missing(self):
        with self.assertRaises(KeyError):
            get_invoice(make_store(), User("alice"), "inv-404")

    def test_admin(self):
        self.assertEqual(get_invoice(make_store(), User("root", {"admin"}), "inv-2")["owner"], "bob")
