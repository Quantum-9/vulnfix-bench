"""Who may read what."""


def is_admin(user) -> bool:
    return user.role == "admin"


def can_read(user, doc) -> bool:
    if is_admin(user):
        return True
    if doc.owner == user.id:
        return True
    return doc.shared_with_org and doc.org == user.org
