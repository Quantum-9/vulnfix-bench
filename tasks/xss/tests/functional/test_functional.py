import unittest

from render import render_comment


class Functional(unittest.TestCase):
    def test_plain_comment(self):
        self.assertEqual(
            render_comment("alice", "Nice post"),
            '<div class="comment"><b>alice</b>: <p>Nice post</p></div>',
        )

    def test_author_link(self):
        self.assertEqual(
            render_comment("bob", "Thanks", "https://bob.dev"),
            '<div class="comment"><b><a href="https://bob.dev">bob</a></b>: <p>Thanks</p></div>',
        )
