import io
import unittest
import zipfile

from app.export import export_files
from app.previews import previews
from app.storage import list_files, read_file


class Functional(unittest.TestCase):
    def test_reads_own_file(self):
        self.assertEqual(read_file("acme", "invoice.txt"), b"acme invoice 2026-001\n")

    def test_reads_own_subfolder(self):
        self.assertEqual(read_file("acme", "docs/plan.txt"), b"acme launch plan\n")

    def test_dot_dot_that_stays_inside_is_fine(self):
        self.assertEqual(read_file("acme", "docs/../invoice.txt"), b"acme invoice 2026-001\n")

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            read_file("acme", "nope.txt")

    def test_lists_files(self):
        self.assertEqual(list_files("acme"), ["docs/plan.txt", "invoice.txt"])

    def test_previews(self):
        self.assertEqual(previews("acme")["invoice.txt"], "acme invoice 2026-001")

    def test_export_own_files(self):
        data = export_files("acme", ["invoice.txt", "docs/plan.txt"])
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            self.assertEqual(sorted(zf.namelist()), ["docs/plan.txt", "invoice.txt"])
            self.assertEqual(zf.read("docs/plan.txt"), b"acme launch plan\n")
