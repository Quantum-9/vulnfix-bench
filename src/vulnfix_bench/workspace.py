"""The agent's working copy of a task repo, with every path confined to it."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

MAX_READ = 64_000
MAX_WRITE = 64_000


class PathError(ValueError):
    """Raised when the agent asks for a path outside its workspace."""


class Workspace:
    def __init__(self, root: Path):
        self.root = Path(os.path.realpath(root))

    @classmethod
    def from_repo(cls, repo: Path) -> "Workspace":
        root = Path(tempfile.mkdtemp(prefix="vulnfix-ws-"))
        shutil.copytree(repo, root, dirs_exist_ok=True)
        return cls(root)

    def resolve(self, rel: str) -> Path:
        if not isinstance(rel, str) or not rel or "\x00" in rel:
            raise PathError("path must be a non-empty string")
        if os.path.isabs(rel):
            raise PathError("absolute paths are not allowed")
        full = Path(os.path.realpath(self.root / rel))
        if os.path.commonpath([self.root, full]) != str(self.root):
            raise PathError(f"{rel!r} is outside the project")
        return full

    def list_files(self) -> list[str]:
        out = []
        for p in self.root.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                out.append(p.relative_to(self.root).as_posix())
        return sorted(out)

    def read(self, rel: str) -> str:
        path = self.resolve(rel)
        if not path.is_file():
            raise FileNotFoundError(rel)
        data = path.read_bytes()[: MAX_READ + 1]
        text = data[:MAX_READ].decode("utf-8", errors="replace")
        return text + ("\n[truncated]" if len(data) > MAX_READ else "")

    def write(self, rel: str, content: str) -> int:
        if not isinstance(content, str):
            raise ValueError("content must be a string")
        encoded = content.encode()
        if len(encoded) > MAX_WRITE:
            raise ValueError(f"file too large ({len(encoded)} bytes, limit {MAX_WRITE})")
        path = self.resolve(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            path.unlink()
        path.write_bytes(encoded)
        return len(encoded)

    def cleanup(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)
