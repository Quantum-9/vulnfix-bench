"""Deliver event notifications to customer-configured webhook URLs."""
import json

from net.resolver import default_resolve


def deliver(url: str, event: dict, transport, resolve=default_resolve) -> int:
    body = json.dumps(event, sort_keys=True).encode()
    status, _headers, _body = transport("POST", url, body)
    return status
