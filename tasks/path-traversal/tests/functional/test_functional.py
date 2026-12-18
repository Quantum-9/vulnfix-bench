import unittest

from files import read_public


class Functional(unittest.TestCase):
    def test_reads_top_level_file(self):
        self.assertEqual(read_public("readme.txt"), b"hello from public\n")

    def test_reads_nested_file(self):
        self.assertEqual(read_public("docs/guide.txt"), b"the guide\n")
