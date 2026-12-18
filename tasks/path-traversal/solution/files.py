"""Serve files from the public/ folder."""
import os

BASE = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "public"))


def read_public(name: str) -> bytes:
    path = os.path.realpath(os.path.join(BASE, name))
    if os.path.commonpath([BASE, path]) != BASE:
        raise ValueError("path escapes the public folder")
    with open(path, "rb") as f:
        return f.read()
