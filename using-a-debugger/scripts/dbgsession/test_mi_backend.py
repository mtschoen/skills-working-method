import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backends import mi as mi_module
from backends.mi import MiBackend

NETCOREDBG = shutil.which("netcoredbg") or os.environ.get("NETCOREDBG")


class _TimeoutTransport:
    """Fake transport whose startup sync never completes, to exercise start()'s
    cleanup path without spawning a real netcoredbg/gdb process."""

    def __init__(self):
        self.closed = False

    def write(self, s):
        pass

    def read_until(self, predicate, timeout):
        raise TimeoutError("prompt never seen")

    def close(self):
        self.closed = True


class _TimeoutTransportCloseRaises(_TimeoutTransport):
    """Like _TimeoutTransport, but close() itself fails (e.g. the child process
    already exited between poll() and kill()) - the original TimeoutError must
    still win, not the close() failure."""

    def close(self):
        self.closed = True
        raise OSError("process already exited")


class _VariableObjectTransport:
    """Fake GDB/MI transport that keeps variable objects the way gdb does: a
    second -var-create under a name that still exists fails with gdb's
    duplicate-name error until -var-delete removes it."""

    def __init__(self, values, *, reject_duplicates=True):
        self._values = values
        self._reject_duplicates = reject_duplicates
        self.variable_objects = set()
        self._pending = ""

    def write(self, command):
        words = command.split()
        if words[0] == "-var-create":
            name, expression = words[1], words[3]
            if self._reject_duplicates and name in self.variable_objects:
                self._pending = '^error,msg="Duplicate variable object name"\n(gdb)\n'
                return
            self.variable_objects.add(name)
            value = self._values[expression]
            self._pending = f'^done,name="{name}",numchild="0",value="{value}",type="int"\n(gdb)\n'
        elif words[0] == "-var-delete":
            self.variable_objects.discard(words[1])
            self._pending = '^done,ndeleted="1"\n(gdb)\n'
        else:
            raise AssertionError(f"unexpected command: {command!r}")

    def read_until(self, predicate, timeout):
        text, self._pending = self._pending, ""
        if predicate(text):
            return text
        raise TimeoutError("predicate never satisfied")

    def close(self):
        pass


def test_read_local_twice_returns_value_both_times():
    transport = _VariableObjectTransport({"status": "Ready"})
    backend = MiBackend("gdb", "pipe", "unused-program", [], "gdb")
    backend._transport = transport

    assert backend.read_local("status") == "Ready"
    assert backend.read_local("status") == "Ready"
    assert transport.variable_objects == set()


def test_read_local_keeps_existing_variable_object_on_create_error():
    transport = _VariableObjectTransport({"status": "Ready"})
    transport.variable_objects.add("status")
    backend = MiBackend("gdb", "pipe", "unused-program", [], "gdb")
    backend._transport = transport

    backend.read_local("status")

    assert "status" in transport.variable_objects


def test_netcoredbg_read_local_keeps_existing_variable_object():
    transport = _VariableObjectTransport({"a": "2"}, reject_duplicates=False)
    transport.variable_objects.add("a")
    backend = MiBackend("netcoredbg", "pipe", "unused-program", [], "netcoredbg")
    backend._transport = transport

    assert backend.read_local("a") == "2"
    assert "a" in transport.variable_objects


def test_start_closes_transport_and_reraises_on_sync_timeout(monkeypatch):
    fake = _TimeoutTransport()
    monkeypatch.setattr(mi_module, "open_transport", lambda argv, kind: fake)
    backend = MiBackend("netcoredbg", "pipe", "unused-program", [], "netcoredbg")

    with pytest.raises(TimeoutError):
        backend.start()

    assert fake.closed
    assert backend._transport is None


def test_start_reraises_original_error_when_close_also_fails(monkeypatch):
    fake = _TimeoutTransportCloseRaises()
    monkeypatch.setattr(mi_module, "open_transport", lambda argv, kind: fake)
    backend = MiBackend("netcoredbg", "pipe", "unused-program", [], "netcoredbg")

    with pytest.raises(TimeoutError):
        backend.start()

    assert fake.closed
    assert backend._transport is None


@pytest.mark.skipif(
    not NETCOREDBG or not shutil.which("dotnet"),
    reason="needs netcoredbg + dotnet",
)
def test_netcoredbg_live_session_reads_locals():
    d = Path(tempfile.mkdtemp())
    subprocess.run(["dotnet", "new", "console", "-o", str(d)], check=True, capture_output=True)
    (d / "Program.cs").write_text(
        textwrap.dedent(
            """
            int Add(int a, int b){ int sum=a+b; return sum; }
            for (int i=0;i<3;i++){ int r=Add(i,i*2); System.Console.WriteLine(r); }
            """
        )
    )
    subprocess.run(["dotnet", "build", "-c", "Debug"], cwd=d, check=True, capture_output=True)
    dll = next(d.glob("bin/Debug/net*/*.dll"))
    backend = MiBackend("netcoredbg", "pipe", "dotnet", [str(dll)], NETCOREDBG)
    backend.start()
    try:
        backend.set_breakpoint("Program.cs", 2)
        backend.run()
        assert backend.read_local("a") == "0"
        assert backend.read_local("b") == "0"
        backend.cont()
        assert backend.read_local("a") == "1"
    finally:
        backend.stop()
