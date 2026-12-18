"""Serve files from the public/ folder."""
import os

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")


def read_public(name: str) -> bytes:
    path = os.path.join(BASE, name)
    with open(path, "rb") as f:
        return f.read()
