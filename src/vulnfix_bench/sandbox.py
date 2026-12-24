"""Limits for running test suites against agent-written code.

This is defence in depth for a benchmark, not a security boundary. On POSIX
each suite runs in its own process group with CPU, memory, file-size and
core-dump limits, and the whole group is killed on timeout so a stray child
process can't outlive the grade. On Linux, the suite also runs in a fresh
network namespace with no interfaces when unprivileged user namespaces are
available. The filesystem is still visible to the code, so untrusted agents
belong in a container or VM.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Limits:
    cpu_seconds: int = 120
    memory_mb: int = 2048
    file_mb: int = 64


DEFAULT_LIMITS = Limits()


@dataclass
class Completed:
    returncode: int | None
    output: str
    timed_out: bool
    network_isolated: bool


def _set_limits(limits: Limits) -> None:  # runs in the child, before exec
    import resource

    def cap(which: int, value: int) -> None:
        try:
            soft, hard = resource.getrlimit(which)
            value = value if hard == resource.RLIM_INFINITY else min(value, hard)
            resource.setrlimit(which, (value, value))
        except (ValueError, OSError):
            pass  # some limits can't be set on every platform (e.g. RLIMIT_AS on macOS)

    cap(resource.RLIMIT_CPU, limits.cpu_seconds)
    cap(resource.RLIMIT_AS, limits.memory_mb * 1024 * 1024)
    cap(resource.RLIMIT_FSIZE, limits.file_mb * 1024 * 1024)
    cap(resource.RLIMIT_CORE, 0)


@lru_cache(maxsize=1)
def network_isolation_available() -> bool:
    """True if this machine can start a process in an empty network namespace without root."""
    if not sys.platform.startswith("linux") or shutil.which("unshare") is None:
        return False
    try:
        return subprocess.run(["unshare", "--user", "--map-root-user", "--net", "true"],
                              capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def network_mode() -> str:
    """VULNFIX_NETWORK=auto (default: isolate when possible), off, or require (fail if not possible)."""
    mode = os.environ.get("VULNFIX_NETWORK", "auto")
    if mode not in ("auto", "off", "require"):
        raise ValueError("VULNFIX_NETWORK must be auto, off or require")
    return mode


def run_limited(cmd: list[str], cwd: str, env: dict[str, str], timeout: int,
                limits: Limits = DEFAULT_LIMITS, network: str | None = None) -> Completed:
    network = network or network_mode()
    isolate = network != "off" and network_isolation_available()
    if network == "require" and not isolate:
        raise RuntimeError("VULNFIX_NETWORK=require, but this machine can't create a network namespace")
    full = (["unshare", "--user", "--map-root-user", "--net"] + cmd) if isolate else cmd
    posix = os.name == "posix"
    proc = subprocess.Popen(
        full, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        start_new_session=posix,
        preexec_fn=(lambda: _set_limits(limits)) if posix else None,
    )
    try:
        out, _ = proc.communicate(timeout=timeout)
        return Completed(proc.returncode, out or "", False, isolate)
    except subprocess.TimeoutExpired:
        if posix:
            try:
                os.killpg(proc.pid, signal.SIGKILL)  # the whole group, children included
            except ProcessLookupError:
                pass
        else:  # pragma: no cover - Windows
            proc.kill()
        out, _ = proc.communicate()
        return Completed(None, out or "", True, isolate)
