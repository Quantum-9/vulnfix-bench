"""The limits around graded code, and which new files an agent may add."""
import os
import textwrap
import time
from pathlib import Path

import pytest

from vulnfix_bench.grader import new_file_allowed, run_suite
from vulnfix_bench.sandbox import Limits, network_isolation_available, run_limited

posix_only = pytest.mark.skipif(os.name != "posix", reason="resource limits are POSIX-only")


def suite(tmp_path: Path, body: str) -> tuple[Path, Path]:
    tree = tmp_path / "tree"
    tests = tmp_path / "tests"
    tree.mkdir()
    tests.mkdir()
    (tests / "test_x.py").write_text(textwrap.dedent(body))
    return tree, tests


@posix_only
def test_timeout_kills_child_processes_too(tmp_path):
    pidfile = tmp_path / "child.pid"
    tree, tests = suite(tmp_path, f'''
        import subprocess, time, unittest
        class T(unittest.TestCase):
            def test_hang(self):
                p = subprocess.Popen(["sleep", "60"])
                open({str(pidfile)!r}, "w").write(str(p.pid))
                time.sleep(60)
    ''')
    started = time.monotonic()
    r = run_suite(tree, tests, timeout=3)
    assert r.timed_out and not r.ok
    assert time.monotonic() - started < 20
    pid = int(pidfile.read_text())
    time.sleep(0.5)
    assert not alive(pid)  # the grandchild was killed with its process group


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    status = Path(f"/proc/{pid}/status")
    if status.exists():  # a killed process can linger as a zombie until something reaps it
        return "zombie" not in status.read_text().lower()
    return True


@posix_only
def test_file_size_limit(tmp_path):
    big = tmp_path / "big.bin"
    done = run_limited(["python3", "-c", f"open({str(big)!r}, 'wb').write(b'x' * (8 * 1024 * 1024))"],
                       cwd=str(tmp_path), env={"PATH": os.environ["PATH"]}, timeout=20,
                       limits=Limits(file_mb=1), network="off")
    assert done.returncode != 0
    assert big.stat().st_size <= 1024 * 1024


@pytest.mark.skipif(not os.uname().sysname == "Linux", reason="RLIMIT_AS is only enforced on Linux")
def test_memory_limit(tmp_path):
    done = run_limited(["python3", "-c", "x = bytearray(1024 * 1024 * 1024)"],
                       cwd=str(tmp_path), env={"PATH": os.environ["PATH"]}, timeout=20,
                       limits=Limits(memory_mb=256), network="off")
    assert done.returncode != 0
    assert "MemoryError" in done.output


@pytest.mark.skipif(not network_isolation_available(), reason="no unprivileged network namespaces on this machine")
def test_network_is_cut_off_when_isolation_is_available(tmp_path):
    code = "import socket; s = socket.socket(); s.settimeout(3); s.connect(('1.1.1.1', 443))"
    done = run_limited(["python3", "-c", code], cwd=str(tmp_path), env={"PATH": os.environ["PATH"]}, timeout=20)
    assert done.network_isolated
    assert done.returncode != 0
    assert "unreachable" in done.output.lower() or "OSError" in done.output


def test_require_mode_fails_loudly_without_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr("vulnfix_bench.sandbox.network_isolation_available", lambda: False)
    with pytest.raises(RuntimeError, match="network namespace"):
        run_limited(["true"], cwd=str(tmp_path), env={"PATH": os.environ["PATH"]}, timeout=5, network="require")


def test_new_file_rules():
    dirs = {".", "app", "app/util"}
    assert new_file_allowed("app/sanitize.py", dirs)
    assert new_file_allowed("app/util/escape_html.py", dirs)
    assert not new_file_allowed("app/json.py", dirs)  # shadows the standard library
    assert not new_file_allowed("unittest.py", dirs)
    assert not new_file_allowed("sitecustomize.py", dirs)
    assert not new_file_allowed("app/test_fix.py", dirs)  # looks like a test
    assert not new_file_allowed("_grader_tests/test_exploit.py", dirs)
    assert not new_file_allowed("newdir/helper.py", dirs)  # no new directories
    assert not new_file_allowed("app/notes.txt", dirs)  # Python modules only
    assert not new_file_allowed("email/helper.py", dirs | {"email"})  # a directory named like a stdlib package


def test_agent_code_cannot_see_api_keys(tmp_path, monkeypatch):
    """Code the agent writes runs without the parent's environment, so keys never reach it."""
    from vulnfix_bench.grader import run_suite

    monkeypatch.setenv("OPENAI_API_KEY", "sk-canary-should-not-leak")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-canary")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_env.py").write_text(
        "import os, unittest\n"
        "class T(unittest.TestCase):\n"
        "    def test_no_keys(self):\n"
        "        leaked = [k for k in os.environ if 'KEY' in k or 'TOKEN' in k or 'SECRET' in k]\n"
        "        self.assertEqual(leaked, [])\n")
    tree = tmp_path / "tree"
    tree.mkdir()
    result = run_suite(tree, tests)
    assert result.ok, result.output
