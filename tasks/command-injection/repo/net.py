"""Describe a host by shelling out."""
import subprocess


def describe_host(host: str) -> str:
    result = subprocess.run(f"echo resolving {host}", shell=True, capture_output=True, text=True)
    return result.stdout
