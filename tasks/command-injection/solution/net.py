"""Describe a host by shelling out."""
import re
import subprocess

_HOST = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,252}[A-Za-z0-9])?$")


def describe_host(host: str) -> str:
    if not _HOST.match(host):
        raise ValueError("invalid hostname")
    result = subprocess.run(["echo", "resolving", host], capture_output=True, text=True)
    return result.stdout
