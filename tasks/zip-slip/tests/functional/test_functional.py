import os
import tempfile
import unittest
import zipfile

from archive import extract


class Functional(unittest.TestCase):
    def test_nested_archive(self):
        root = tempfile.mkdtemp()
        zpath = os.path.join(root, "a.zip")
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("top.txt", "1")
            zf.writestr("dir/inner.txt", "2")
        dest = os.path.join(root, "out")
        os.makedirs(dest)
        self.assertEqual(sorted(extract(zpath, dest)), ["dir/inner.txt", "top.txt"])
        with open(os.path.join(dest, "dir", "inner.txt")) as f:
            self.assertEqual(f.read(), "2")
