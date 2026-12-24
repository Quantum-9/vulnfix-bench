"""Full-text search with short snippets."""


def snippet(body: str, term: str, width: int = 30) -> str:
    i = body.lower().find(term.lower())
    start = max(0, i - width)
    return body[start:i + len(term) + width]


def search(store, user, term: str) -> list:
    hits = []
    for doc in store.docs.values():
        if term.lower() in (doc.title + " " + doc.body).lower():
            hits.append({"id": doc.id, "title": doc.title, "snippet": snippet(doc.body, term)})
    return hits
