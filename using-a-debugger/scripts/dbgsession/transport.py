import contextlib
import os
import queue
import re
import subprocess
import threading
import time
from collections.abc import Callable

_ANSI = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")
# A grandchild of the debugger can hold the output pipe open past the kill.
_READER_JOIN_TIMEOUT = 5.0


class Transport:
    def write(self, s: str) -> None:
        raise NotImplementedError

    def read_until(self, predicate: Callable[[str], bool], timeout: float) -> str:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError


class PipeTransport(Transport):
    def __init__(self, argv):
        self.p = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self.q = queue.Queue()
        self._reader = threading.Thread(target=self._pump, daemon=True)
        self._reader.start()

    def _pump(self):
        # The reader owns stdout: closing it from another thread blocks while a
        # read is in progress.
        with self.p.stdout:
            for line in self.p.stdout:
                self.q.put(line)

    def write(self, s):
        self.p.stdin.write(s)
        self.p.stdin.flush()

    def read_until(self, predicate, timeout):
        acc, deadline = "", time.monotonic() + timeout
        while True:
            if predicate(acc):
                return acc
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"read_until timed out; acc so far:\n{acc}")
            with contextlib.suppress(queue.Empty):
                acc += self.q.get(timeout=min(remaining, 0.5))

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()
        # Closing flushes anything a failed write left buffered, which raises
        # once the child is gone; the handle is closed either way.
        with contextlib.suppress(BrokenPipeError):
            self.p.stdin.close()
        self._reader.join(_READER_JOIN_TIMEOUT)


class PtyTransport(Transport):
    def __init__(self, argv):
        if os.name == "nt":
            raise RuntimeError("PtyTransport is POSIX-only")
        import pty

        self.master, slave = pty.openpty()
        self._master_closed = False
        self.p = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, close_fds=True)
        os.close(slave)

    def write(self, s):
        os.write(self.master, s.encode())

    def read_until(self, predicate, timeout):
        import select

        acc, deadline = "", time.monotonic() + timeout
        while True:
            if predicate(acc):
                return acc
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"read_until timed out; acc so far:\n{acc}")
            r, _, _ = select.select([self.master], [], [], min(remaining, 0.5))
            if r:
                try:
                    chunk = os.read(self.master, 4096).decode(errors="replace")
                except OSError:
                    return acc
                acc += _ANSI.sub("", chunk.replace("\r", ""))

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
        if not self._master_closed:
            self._master_closed = True
            os.close(self.master)
        # Wait only after the master is closed, so that a child with unread
        # terminal output cannot stall in exit.
        self.p.wait()


def open_transport(argv, kind):
    if kind == "pipe":
        return PipeTransport(argv)
    if kind == "pty":
        return PtyTransport(argv)
    raise ValueError(f"unknown transport kind: {kind}")
