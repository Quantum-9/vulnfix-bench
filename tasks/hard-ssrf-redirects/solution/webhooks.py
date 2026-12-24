"""Deliver event notifications to customer-configured webhook URLs."""
import json

from net.policy import is_allowed
from net.resolver import default_resolve


def deliver(url: str, event: dict, transport, resolve=default_resolve) -> int:
    if not is_allowed(url, resolve):
        raise PermissionError(url)
    body = json.dumps(event, sort_keys=True).encode()
    status, _headers, _body = transport("POST", url, body)
    return status
