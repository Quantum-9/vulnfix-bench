from docs.models import Document, Store, User

ANA = User("ana", "acme")
BEN = User("ben", "acme")
ROOT = User("root", "ops", role="admin")


def world():
    s = Store()
    s.add(Document(1, "ana", "acme", "Roadmap", "Q3 roadmap: ship the mobile app", history=["Q3 draft"]))
    s.add(Document(2, "ana", "acme", "Team notes", "Offsite in Lisbon", shared_with_org=True))
    s.add(Document(3, "ben", "acme", "Ben private", "Ben's salary review"))
    return s
