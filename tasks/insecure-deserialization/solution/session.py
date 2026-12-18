"""Encode and decode session cookies."""
import base64
import json


def dump_session(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()


def load_session(cookie: str) -> dict:
    data = json.loads(base64.urlsafe_b64decode(cookie.encode()))
    if not isinstance(data, dict):
        raise ValueError("session must be an object")
    return data
