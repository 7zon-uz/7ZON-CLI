import os
import shutil
import subprocess

import pytest

from zon7 import shell


def test_posix_argv_with_marker():
    args = shell.argv("echo hi", marker="__M__", windows=False)
    assert args[1] == "-c" and "echo hi" in args[2] and '__M__%s' in args[2]


def test_windows_powershell_argv():
    args = shell.argv("Get-ChildItem", marker="__M__", ps="pwsh.exe", windows=True)
    assert args[0] == "pwsh.exe" and "-NonInteractive" in args and args[-2] == "-Command"
    script = args[-1]
    assert script.startswith("[Console]::OutputEncoding")  # UTF-8 chiqish
    assert "Get-ChildItem" in script and "__M__$((Get-Location).Path)" in script and "exit $__7zon_rc" in script


def test_windows_interactive_has_no_noninteractive_flag():
    args = shell.argv("gh auth login", interactive=True, ps="powershell.exe", windows=True)
    assert "-NonInteractive" not in args


def test_windows_cmd_fallback():
    args = shell.argv("dir", marker="__M__", ps="", windows=True)
    assert args[:4] == ["cmd.exe", "/d", "/s", "/c"] and "__M__%CD%" in args[4]


@pytest.mark.skipif(not shutil.which("pwsh"), reason="PowerShell o'rnatilmagan")
def test_real_powershell_marker_and_exit_code(tmp_path):
    (tmp_path / "sub").mkdir()
    args = shell.argv("Set-Location sub; Write-Output 'salom'; exit 3", marker="__M__", ps=shutil.which("pwsh"), windows=True)
    proc = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True)
    assert "salom" in proc.stdout and proc.returncode == 3
