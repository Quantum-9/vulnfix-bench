import os

import pytest

from vulnfix_bench.workspace import PathError, Workspace


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text("y = 2\n")
    return Workspace(tmp_path)


def test_read_and_list(ws):
    assert ws.list_files() == ["app.py", "pkg/mod.py"]
    assert ws.read("pkg/mod.py") == "y = 2\n"


def test_write_creates_and_replaces(ws):
    ws.write("app.py", "x = 3\n")
    assert ws.read("app.py") == "x = 3\n"


@pytest.mark.parametrize("bad", ["../outside.txt", "pkg/../../outside.txt", "/etc/passwd", "", "a\x00b"])
def test_rejects_paths_outside(ws, bad):
    with pytest.raises(PathError):
        ws.resolve(bad)


def test_rejects_symlink_escape(ws, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (outside / "secret.txt").write_text("secret")
    os.symlink(outside, ws.root / "link")
    with pytest.raises(PathError):
        ws.read("link/secret.txt")
    with pytest.raises(PathError):
        ws.write("link/new.txt", "x")
    assert not (outside / "new.txt").exists()


def test_write_size_limit(ws):
    with pytest.raises(ValueError):
        ws.write("big.txt", "a" * 70_000)
