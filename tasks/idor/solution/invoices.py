"""Invoice lookup."""
from dataclasses import dataclass, field


@dataclass
class User:
    id: str
    roles: set = field(default_factory=set)


def make_store() -> dict:
    return {
        "inv-1": {"owner": "alice", "amount": 120},
        "inv-2": {"owner": "bob", "amount": 75},
    }


def get_invoice(store: dict, user: User, invoice_id: str) -> dict:
    invoice = store[invoice_id]
    if invoice["owner"] != user.id and "admin" not in user.roles:
        raise PermissionError("not your invoice")
    return invoice
