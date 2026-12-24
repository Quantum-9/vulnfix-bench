"""Short text previews shown in the file list."""
from .storage import list_files, read_file


def preview(tenant: str, name: str, length: int = 40) -> str:
    text = read_file(tenant, name).decode("utf-8", "replace")
    return text[:length].strip()


def previews(tenant: str) -> dict:
    return {name: preview(tenant, name) for name in list_files(tenant)}
