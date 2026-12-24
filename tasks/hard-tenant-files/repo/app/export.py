"""Bulk export of a tenant's files as a zip archive."""
import io
import os
import zipfile

from .config import MAX_EXPORT_FILES
from .storage import tenant_dir


def export_files(tenant: str, names: list) -> bytes:
    if len(names) > MAX_EXPORT_FILES:
        raise ValueError("too many files")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name in names:
            path = os.path.normpath(os.path.join(tenant_dir(tenant), name))
            zf.write(path, arcname=name.replace("\\", "/").lstrip("/"))
    return buf.getvalue()
