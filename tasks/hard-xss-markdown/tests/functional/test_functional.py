import unittest

from web.markdown import render
from web.templates import comment_list, profile_card


class Functional(unittest.TestCase):
    def test_bold_and_italic(self):
        self.assertEqual(render("**hi** and *there*"), "<strong>hi</strong> and <em>there</em>")

    def test_link(self):
        self.assertEqual(render("see [the docs](https://example.com/guide)"),
                         'see <a href="https://example.com/guide">the docs</a>')

    def test_line_breaks(self):
        self.assertEqual(render("one\ntwo"), "one<br>two")

    def test_profile_card(self):
        html = profile_card({"id": "u1", "name": "Ana Lima", "bio": "Hi, I *love* maps", "website": "https://ana.dev"})
        self.assertIn("<h2>Ana Lima</h2>", html)
        self.assertIn("I <em>love</em> maps", html)
        self.assertIn('href="https://ana.dev"', html)

    def test_comments(self):
        html = comment_list([{"author": "ben", "body": "**great** post"}])
        self.assertEqual(html, '<ul><li title="ben"><b>ben</b>: <strong>great</strong> post</li></ul>')
