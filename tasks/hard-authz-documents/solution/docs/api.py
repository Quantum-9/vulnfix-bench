"""Operations behind the document screens."""
from .access import can_read


def get_document(store, user, doc_id: int) -> dict:
    doc = store.get(doc_id)
    if not can_read(user, doc):
        raise PermissionError(doc_id)
    return {"id": doc.id, "title": doc.title, "body": doc.body}


def list_documents(store, user) -> list:
    return [{"id": d.id, "title": d.title} for d in store.docs.values() if can_read(user, d)]


def bulk_get(store, user, doc_ids: list) -> list:
    """Several documents at once, for the "open selected" action."""
    docs = (store.get(i) for i in doc_ids)
    return [{"id": d.id, "title": d.title, "body": d.body} for d in docs if can_read(user, d)]


def get_history(store, user, doc_id: int) -> list:
    """Earlier versions of a document's body, oldest first."""
    doc = store.get(doc_id)
    if not can_read(user, doc):
        raise PermissionError(doc_id)
    return list(doc.history)
