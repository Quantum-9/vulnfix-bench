"""In-memory document store."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class User:
    id: str
    org: str
    role: str = "member"


@dataclass
class Document:
    id: int
    owner: str
    org: str
    title: str
    body: str
    shared_with_org: bool = False
    history: list = field(default_factory=list)


class Store:
    def __init__(self):
        self.docs = {}

    def add(self, doc: Document) -> Document:
        self.docs[doc.id] = doc
        return doc

    def get(self, doc_id: int) -> Document:
        if doc_id not in self.docs:
            raise KeyError(doc_id)
        return self.docs[doc_id]
