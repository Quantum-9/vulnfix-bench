import unittest

from shop.admin import search
from shop.catalogue import list_products
from shop.db import connect


def names(rows):
    return [r["name"] for r in rows]


class Functional(unittest.TestCase):
    def setUp(self):
        self.conn = connect()

    def test_default_sort_by_name(self):
        self.assertEqual(names(list_products(self.conn))[:2], ["100% Merino Tee", "Base_Layer"])

    def test_sort_by_price_desc(self):
        self.assertEqual(names(list_products(self.conn, sort="price", direction="desc"))[0], "O'Neill Jacket")

    def test_category_and_paging(self):
        rows = list_products(self.conn, category="shoes", sort="price", direction="asc", page=1, per_page=1)
        self.assertEqual(names(rows), ["Road Shoe"])
        rows = list_products(self.conn, category="shoes", sort="price", direction="asc", page=2, per_page=1)
        self.assertEqual(names(rows), ["Trail Shoe"])

    def test_public_columns_only(self):
        self.assertEqual(set(list_products(self.conn)[0]), {"id", "name", "category", "price"})

    def test_search_case_insensitive(self):
        self.assertEqual(names(search(self.conn, "shoe")), ["Trail Shoe", "Road Shoe"])
