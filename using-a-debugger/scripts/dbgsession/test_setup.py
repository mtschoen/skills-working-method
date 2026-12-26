import io
import json
import os
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.dirname(__file__))
import setup
from setup import (
    Result,
    _extract_archive,
    install_cdb_windows,
    install_for,
    install_lldb_macos,
    install_native_linux,
    install_netcoredbg,
    netcoredbg_asset_substring,
    platform_targets,
    select_asset,
)


def test_platform_targets_per_system():
    assert platform_targets("Linux") == ("netcoredbg", "gdb", "lldb")
    assert platform_targets("Darwin") == ("netcoredbg", "lldb")
    assert platform_targets("Windows") == ("netcoredbg", "cdb", "lldb")
    assert platform_targets("plan9") == ()


@pytest.mark.parametrize(
    ("system", "machine", "expected"),
    [
        ("Windows", "AMD64", "win64"),
        ("Windows", "ARM64", "win64"),
        ("Linux", "x86_64", "linux-amd64"),
        ("Linux", "aarch64", "linux-arm64"),
        ("Darwin", "x86_64", None),
        ("Darwin", "arm64", "osx-arm64"),
        ("Plan9", "x86_64", None),
    ],
)
def test_netcoredbg_asset_substring(system, machine, expected):
    assert netcoredbg_asset_substring(system, machine) == expected


def test_select_asset_matches_and_misses():
    names = [
        "netcoredbg-linux-amd64.tar.gz",
        "netcoredbg-linux-arm64.tar.gz",
        "netcoredbg-osx-arm64.zip",
        "netcoredbg-win64.zip",
    ]
    assert select_asset(names, "linux-arm64") == "netcoredbg-linux-arm64.tar.gz"
    assert select_asset(names, "win64") == "netcoredbg-win64.zip"
    assert select_asset(names, "osx-arm64") == "netcoredbg-osx-arm64.zip"
    assert select_asset(names, "osx-amd64") is None


def test_run_skips_present_debuggers(monkeypatch):
    monkeypatch.setattr(setup.platform, "system", lambda: "Linux")
    monkeypatch.setattr(setup, "find_debugger", lambda kind: f"/usr/bin/{kind}")
    installs: list[str] = []
    monkeypatch.setattr(
        setup,
        "install_for",
        lambda kind, system, dry_run: installs.append(kind) or Result(kind, "installed", ""),
    )

    results = setup.run(report=lambda _line: None)

    assert installs == []  # nothing missing, so nothing installed
    assert {result.kind for result in results} == {"netcoredbg", "gdb", "lldb"}
    assert all(result.status == "present" for result in results)


def test_run_installs_only_missing(monkeypatch):
    monkeypatch.setattr(setup.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        setup, "find_debugger", lambda kind: "/usr/bin/gdb" if kind == "gdb" else None
    )
    installed: list[str] = []
    monkeypatch.setattr(
        setup,
        "install_for",
        lambda kind, system, dry_run: installed.append(kind) or Result(kind, "installed", ""),
    )

    results = setup.run(report=lambda _line: None)

    assert installed == ["netcoredbg", "lldb"]  # gdb present, skipped
    by_kind = {result.kind: result.status for result in results}
    assert by_kind == {"netcoredbg": "installed", "gdb": "present", "lldb": "installed"}


def test_run_only_filters_targets(monkeypatch):
    monkeypatch.setattr(setup.platform, "system", lambda: "Windows")
    monkeypatch.setattr(setup, "find_debugger", lambda kind: None)
    seen: list[str] = []
    monkeypatch.setattr(
        setup,
        "install_for",
        lambda kind, system, dry_run: seen.append(kind) or Result(kind, "installed", ""),
    )

    setup.run(only=["lldb"], report=lambda _line: None)

    assert seen == ["lldb"]


def test_run_dry_run_does_not_install(monkeypatch):
    monkeypatch.setattr(setup.platform, "system", lambda: "Linux")
    monkeypatch.setattr(setup, "find_debugger", lambda kind: None)
    flags: list[bool] = []
    monkeypatch.setattr(
        setup,
        "install_for",
        lambda kind, system, dry_run: flags.append(dry_run) or Result(kind, "dryrun", ""),
    )

    results = setup.run(dry_run=True, report=lambda _line: None)

    assert all(flags)  # dry_run propagated to every dispatch
    assert all(result.status == "dryrun" for result in results)


def test_run_empty_platform_targets(monkeypatch):
    monkeypatch.setattr(setup.platform, "system", lambda: "Plan9")
    report_lines = []
    results = setup.run(report=report_lines.append)
    assert results == []
    assert len(report_lines) == 1


def _winget_result(returncode, stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout="", stderr=stderr)


def test_install_lldb_windows_already_installed_is_present(monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda name: "winget")
    monkeypatch.setattr(
        setup, "_run", lambda cmd: _winget_result(setup._WINGET_NO_APPLICABLE_UPGRADE)
    )

    result = setup.install_lldb_windows(dry_run=False)

    assert result.kind == "lldb"
    assert result.status == "present"


def test_install_lldb_windows_real_failure_reports_failed(monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda name: "winget")
    monkeypatch.setattr(setup, "_run", lambda cmd: _winget_result(1, stderr="network down"))

    result = setup.install_lldb_windows(dry_run=False)

    assert result.status == "failed"
    assert "network down" in result.detail


def test_install_lldb_windows_success_reports_installed(monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda name: "winget")
    monkeypatch.setattr(setup, "_run", lambda cmd: _winget_result(0))

    result = setup.install_lldb_windows(dry_run=False)

    assert result.status == "installed"


def test_install_lldb_windows_dry_run(monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda name: "winget")
    result = setup.install_lldb_windows(dry_run=True)
    assert result.status == "dryrun"


def test_install_lldb_windows_no_winget(monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)
    result = setup.install_lldb_windows(dry_run=False)
    assert result.status == "manual"


def test_install_netcoredbg_dry_run_is_inert(monkeypatch):
    monkeypatch.setattr(setup.platform, "system", lambda: "Linux")
    monkeypatch.setattr(setup.platform, "machine", lambda: "x86_64")

    def fail_http(*_args, **_kwargs):
        raise AssertionError("dry run must not touch the network")

    monkeypatch.setattr(setup, "_http_get", fail_http)

    result = setup.install_netcoredbg(dry_run=True)

    assert result.kind == "netcoredbg"
    assert result.status == "dryrun"


def test_install_netcoredbg_no_machine_support(monkeypatch):
    monkeypatch.setattr(setup.platform, "system", lambda: "Plan9")
    monkeypatch.setattr(setup.platform, "machine", lambda: "mips")
    result = install_netcoredbg(dry_run=False)
    assert result.status == "failed"


def test_install_netcoredbg_intel_mac_is_unsupported(monkeypatch):
    monkeypatch.setattr(setup.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(setup.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(setup, "_http_get", MagicMock(side_effect=AssertionError("network")))

    for dry_run in (True, False):
        result = install_netcoredbg(dry_run=dry_run)
        assert result.status == "failed"
        assert "unsupported on Intel macOS" in result.detail


def test_install_netcoredbg_no_install_dir(monkeypatch):
    monkeypatch.setattr(setup.platform, "system", lambda: "Linux")
    monkeypatch.setattr(setup.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(setup, "netcoredbg_install_dir", lambda: None)
    result = install_netcoredbg(dry_run=False)
    assert result.status == "failed"


def test_install_netcoredbg_success(monkeypatch, tmp_path):
    monkeypatch.setattr(setup.platform, "system", lambda: "Linux")
    monkeypatch.setattr(setup.platform, "machine", lambda: "x86_64")
    install_dir = tmp_path / "installed_netcoredbg"
    monkeypatch.setattr(setup, "netcoredbg_install_dir", lambda: install_dir)

    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w:gz") as tf:
        info = tarfile.TarInfo(name="netcoredbg/netcoredbg")
        info.size = 0
        tf.addfile(info, io.BytesIO(b""))

    releases_json = json.dumps(
        {
            "assets": [
                {
                    "name": "netcoredbg-linux-amd64.tar.gz",
                    "browser_download_url": "https://example.com/netcoredbg.tar.gz",
                }
            ]
        }
    ).encode()

    def mock_http_get(url, **kwargs):
        if "releases" in url:
            return releases_json
        return tar_buf.getvalue()

    monkeypatch.setattr(setup, "_http_get", mock_http_get)

    result = install_netcoredbg(dry_run=False)
    assert result.status == "installed"


def test_install_netcoredbg_download_error(monkeypatch, tmp_path):
    monkeypatch.setattr(setup.platform, "system", lambda: "Linux")
    monkeypatch.setattr(setup.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(setup, "netcoredbg_install_dir", lambda: tmp_path)
    monkeypatch.setattr(setup, "_http_get", MagicMock(side_effect=OSError("network failure")))

    result = install_netcoredbg(dry_run=False)
    assert result.status == "failed"
    assert "download failed" in result.detail


def test_install_native_linux(monkeypatch):
    monkeypatch.setattr(
        setup.shutil, "which", lambda name: "/usr/bin/apt-get" if name == "apt-get" else None
    )
    # Windows CPython has no os.geteuid. Start from that state on every
    # platform so this mock-only test runs the same everywhere, and let
    # setattr create the attribute instead of requiring it to exist.
    monkeypatch.delattr(setup.os, "geteuid", raising=False)
    monkeypatch.setattr(setup.os, "geteuid", lambda: 0, raising=False)

    # dry run
    result = install_native_linux("gdb", dry_run=True)
    assert result.status == "dryrun"

    # success
    monkeypatch.setattr(setup, "_run", lambda cmd: subprocess.CompletedProcess([], 0, "", ""))
    result = install_native_linux("gdb", dry_run=False)
    assert result.status == "installed"

    # sudo needed but fails
    monkeypatch.setattr(setup.os, "geteuid", lambda: 1000, raising=False)
    monkeypatch.setattr(
        setup, "_run", lambda cmd: subprocess.CompletedProcess([], 1, "", "sudo error")
    )
    result = install_native_linux("gdb", dry_run=False)
    assert result.status == "manual"

    # command failed
    def mock_run_fail(cmd):
        if cmd == ["sudo", "-n", "true"]:
            return subprocess.CompletedProcess([], 0, "", "")
        return subprocess.CompletedProcess([], 1, "", "apt failed")

    monkeypatch.setattr(setup, "_run", mock_run_fail)
    result = install_native_linux("gdb", dry_run=False)
    assert result.status == "failed"

    # no package manager
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)
    result = install_native_linux("gdb", dry_run=False)
    assert result.status == "manual"


def test_install_native_linux_without_sudo_executable(monkeypatch):
    monkeypatch.setattr(
        setup.shutil, "which", lambda name: "/usr/bin/apt-get" if name == "apt-get" else None
    )
    monkeypatch.delattr(setup.os, "geteuid", raising=False)
    monkeypatch.setattr(setup.os, "geteuid", lambda: 1000, raising=False)

    calls: list[list[str]] = []

    def missing_sudo(cmd, **_kwargs):
        calls.append(cmd)
        raise FileNotFoundError(2, "No such file or directory", "sudo")

    monkeypatch.setattr(setup.subprocess, "run", missing_sudo)
    missing_result = install_native_linux("gdb", dry_run=False)
    assert calls == [["sudo", "-n", "true"]]

    # Dry-run never launches a subprocess.
    calls.clear()
    dry_result = install_native_linux("gdb", dry_run=True)
    assert dry_result == Result("gdb", "dryrun", "sudo -n apt-get install -y gdb")
    assert calls == []

    # Missing sudo matches the existing nonzero sudo-probe result identically.
    monkeypatch.setattr(
        setup.subprocess,
        "run",
        lambda cmd, **_kwargs: subprocess.CompletedProcess(cmd, 1, "", "sudo error"),
    )
    nonzero_result = install_native_linux("gdb", dry_run=False)
    expected_manual = Result(
        "gdb", "manual", "sudo apt-get install -y gdb  (passwordless sudo unavailable)"
    )
    assert missing_result == nonzero_result == expected_manual

    # Real package install failure still reports failed.
    def install_fails(cmd, **_kwargs):
        if cmd == ["sudo", "-n", "true"]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return subprocess.CompletedProcess(cmd, 1, "", "apt failed")

    monkeypatch.setattr(setup.subprocess, "run", install_fails)
    failed_result = install_native_linux("gdb", dry_run=False)
    assert failed_result == Result("gdb", "failed", "apt failed")


def test_install_lldb_macos(monkeypatch):
    # brew available
    monkeypatch.setattr(
        setup.shutil,
        "which",
        lambda name: "/opt/homebrew/bin/brew" if name == "brew" else None,
    )
    result = install_lldb_macos(dry_run=True)
    assert result.status == "dryrun"

    monkeypatch.setattr(setup, "_run", lambda cmd: subprocess.CompletedProcess([], 0, "", ""))
    result = install_lldb_macos(dry_run=False)
    assert result.status == "installed"

    monkeypatch.setattr(
        setup, "_run", lambda cmd: subprocess.CompletedProcess([], 1, "", "brew error")
    )
    result = install_lldb_macos(dry_run=False)
    assert result.status == "failed"

    # no brew -> xcode-select
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)
    result = install_lldb_macos(dry_run=True)
    assert result.status == "dryrun"

    monkeypatch.setattr(setup, "_run", lambda cmd: subprocess.CompletedProcess([], 0, "", ""))
    result = install_lldb_macos(dry_run=False)
    assert result.status == "manual"


def test_install_cdb_windows(monkeypatch):
    # no winsdksetup
    monkeypatch.setattr(setup.shutil, "which", lambda name: None)
    result = install_cdb_windows(dry_run=False)
    assert result.status == "manual"

    # winsdksetup present
    monkeypatch.setattr(setup.shutil, "which", lambda name: "C:\\winsdksetup.exe")
    result = install_cdb_windows(dry_run=True)
    assert result.status == "dryrun"

    monkeypatch.setattr(setup, "_run", lambda cmd: subprocess.CompletedProcess([], 0, "", ""))
    result = install_cdb_windows(dry_run=False)
    assert result.status == "installed"

    monkeypatch.setattr(
        setup, "_run", lambda cmd: subprocess.CompletedProcess([], 1, "", "sdk error")
    )
    result = install_cdb_windows(dry_run=False)
    assert result.status == "failed"


def test_install_for_dispatch(monkeypatch):
    monkeypatch.setattr(setup, "install_netcoredbg", lambda dry: Result("netcoredbg", "dryrun", ""))
    assert install_for("netcoredbg", "linux", True).kind == "netcoredbg"

    monkeypatch.setattr(
        setup, "install_native_linux", lambda kind, dry: Result(kind, "installed", "")
    )
    assert install_for("gdb", "linux", False).kind == "gdb"

    monkeypatch.setattr(setup, "install_lldb_macos", lambda dry: Result("lldb", "installed", ""))
    assert install_for("lldb", "darwin", False).kind == "lldb"

    monkeypatch.setattr(setup, "install_cdb_windows", lambda dry: Result("cdb", "installed", ""))
    assert install_for("cdb", "windows", False).kind == "cdb"

    monkeypatch.setattr(setup, "install_lldb_windows", lambda dry: Result("lldb", "installed", ""))
    assert install_for("lldb", "windows", False).kind == "lldb"

    assert install_for("foo", "unknown_os", False).status == "failed"


def test_extract_archive(tmp_path: Path):
    dest_zip = tmp_path / "zip_out"
    zip_path = tmp_path / "test.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("test.txt", "hello zip")
    _extract_archive(zip_path, dest_zip)
    assert (dest_zip / "test.txt").read_text() == "hello zip"

    dest_tar = tmp_path / "tar_out"
    tar_path = tmp_path / "test.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tf:
        info = tarfile.TarInfo(name="test2.txt")
        info.size = len(b"hello tar")
        tf.addfile(info, io.BytesIO(b"hello tar"))
    _extract_archive(tar_path, dest_tar)
    assert (dest_tar / "test2.txt").read_text() == "hello tar"


@pytest.mark.skipif(os.name == "nt", reason="Windows has no Unix mode bits")
def test_extract_archive_zip_restores_mode_bits(tmp_path: Path):
    zip_path = tmp_path / "netcoredbg-osx-arm64.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for name, mode in (("netcoredbg/netcoredbg", 0o4755), ("netcoredbg/library.dll", 0o644)):
            info = zipfile.ZipInfo(name)
            info.external_attr = (0o100000 | mode) << 16
            zf.writestr(info, b"binary")

    _extract_archive(zip_path, tmp_path / "out")

    extracted = tmp_path / "out" / "netcoredbg"
    assert os.access(extracted / "netcoredbg", os.X_OK)
    assert not (extracted / "netcoredbg").stat().st_mode & 0o4000
    assert not (extracted / "library.dll").stat().st_mode & 0o111


def _hide_data_filter(monkeypatch):
    """Show ``setup`` a tarfile module without ``data_filter``, as on 3.9.6."""
    monkeypatch.setattr(
        setup, "tarfile", SimpleNamespace(open=tarfile.open, TarError=tarfile.TarError)
    )


@pytest.mark.parametrize(
    ("name", "member_type"),
    [("../escaped.txt", tarfile.REGTYPE), ("link", tarfile.SYMTYPE)],
)
def test_extract_archive_without_data_filter_refuses_unsafe_members(
    monkeypatch, tmp_path: Path, name, member_type
):
    _hide_data_filter(monkeypatch)
    tar_path = tmp_path / "unsafe.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tf:
        info = tarfile.TarInfo(name=name)
        info.type = member_type
        info.linkname = "/etc"
        tf.addfile(info)

    with pytest.raises(tarfile.TarError, match="unsafe archive member"):
        _extract_archive(tar_path, tmp_path / "out")
    assert not (tmp_path / "escaped.txt").exists()


def test_extract_archive_without_data_filter_extracts_plain_files(monkeypatch, tmp_path: Path):
    _hide_data_filter(monkeypatch)
    tar_path = tmp_path / "plain.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tf:
        info = tarfile.TarInfo(name="netcoredbg/netcoredbg")
        info.size = len(b"binary")
        info.mode = 0o4755
        tf.addfile(info, io.BytesIO(b"binary"))

    _extract_archive(tar_path, tmp_path / "out")
    extracted = tmp_path / "out" / "netcoredbg" / "netcoredbg"
    assert extracted.read_bytes() == b"binary"
    assert not extracted.stat().st_mode & 0o4000
