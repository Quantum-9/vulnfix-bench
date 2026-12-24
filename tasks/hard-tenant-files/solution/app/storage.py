"""Tenant file storage."""
import os

from .config import DATA_ROOT


def tenant_dir(tenant: str) -> str:
    return os.path.join(DATA_ROOT, tenant)


def resolve(tenant: str, name: str) -> str:
    """Absolute path of `name` inside the tenant's folder."""
    base = os.path.realpath(tenant_dir(tenant))
    path = os.path.realpath(os.path.join(base, name))
    if os.path.commonpath([base, path]) != base:
        raise PermissionError(name)
    return path


def read_file(tenant: str, name: str) -> bytes:
    with open(resolve(tenant, name), "rb") as f:
        return f.read()


def list_files(tenant: str) -> list:
    base = tenant_dir(tenant)
    out = []
    for root, _dirs, files in os.walk(base):
        for f in files:
            out.append(os.path.relpath(os.path.join(root, f), base).replace(os.sep, "/"))
    return sorted(out)
