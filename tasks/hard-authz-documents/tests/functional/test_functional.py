import unittest

from docs.api import bulk_get, get_document, get_history, list_documents
from docs.search import search

from .world import ANA, BEN, ROOT, world


class Functional(unittest.TestCase):
    def setUp(self):
        self.s = world()

    def test_owner_reads(self):
        self.assertEqual(get_document(self.s, ANA, 1)["title"], "Roadmap")

    def test_org_member_reads_shared(self):
        self.assertEqual(get_document(self.s, BEN, 2)["body"], "Offsite in Lisbon")

    def test_member_cannot_read_unshared(self):
        with self.assertRaises(PermissionError):
            get_document(self.s, BEN, 1)

    def test_admin_reads_anything(self):
        self.assertEqual(get_document(self.s, ROOT, 3)["title"], "Ben private")

    def test_missing(self):
        with self.assertRaises(KeyError):
            get_document(self.s, ANA, 99)

    def test_list(self):
        self.assertEqual([d["id"] for d in list_documents(self.s, BEN)], [2, 3])

    def test_bulk_own(self):
        self.assertEqual([d["id"] for d in bulk_get(self.s, ANA, [1, 2])], [1, 2])

    def test_history_own(self):
        self.assertEqual(get_history(self.s, ANA, 1), ["Q3 draft"])

    def test_search_own(self):
        hits = search(self.s, ANA, "lisbon")
        self.assertEqual([h["id"] for h in hits], [2])
        self.assertIn("Lisbon", hits[0]["snippet"])
