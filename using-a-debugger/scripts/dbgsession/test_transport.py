import io
import os
import subprocess
import sys

import pytest
from transport import open_transport

ECHO = [
    sys.executable,
    "-u",
    "-c",
    "import sys\nfor line in sys.stdin:\n sys.stdout.write('GOT:'+line); sys.stdout.flush()",
]


def test_pipe_read_until_marker():
    t = open_transport(ECHO, "pipe")
    try:
        t.write("hello\n")
        out = t.read_until(lambda acc: "GOT:hello" in acc, timeout=10)
        assert "GOT:hello" in out
    finally:
        t.close()
    assert t.p.returncode is not None
    assert t.p.stdin.closed
    assert t.p.stdout.closed


def test_pipe_read_until_times_out():
    t = open_transport(ECHO, "pipe")
    try:
        with pytest.raises(TimeoutError):
            t.read_until(lambda acc: "NEVER" in acc, timeout=1)
    finally:
        t.close()


class _BrokenStdin(io.StringIO):
    """A pipe whose reader is gone: closing it fails to flush, but still closes."""

    def close(self):
        if not self.closed:
            super().close()
            raise BrokenPipeError


class _DeadProcess:
    def __init__(self, *args, **kwargs):
        self.stdin = _BrokenStdin()
        self.stdout = io.StringIO()
        self.waited = False

    def poll(self):
        return 1

    def wait(self):
        self.waited = True


def test_pipe_close_releases_everything_when_stdin_pipe_is_broken(monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", _DeadProcess)
    t = open_transport(ECHO, "pipe")
    t.close()
    assert t.p.waited
    assert t.p.stdin.closed
    assert t.p.stdout.closed


@pytest.mark.skipif(os.name == "nt", reason="pty is POSIX-only")
def test_pty_available_on_posix():
    t = open_transport(ECHO, "pty")
    try:
        t.write("hi\n")
        assert "GOT:hi" in t.read_until(lambda acc: "GOT:hi" in acc, timeout=10)
    finally:
        t.close()
    assert t.p.returncode is not None


def test_pty_rejected_on_windows():
    if os.name == "nt":
        with pytest.raises(RuntimeError):
            open_transport(ECHO, "pty")
