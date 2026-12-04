"""Haqiqiy PowerShell bilan: 7ZON Windows rejimida (PATH da pwsh bo'lsa ishlaydi)."""
import io
import shutil

import pytest
from rich.console import Console

from zon7 import shell
from zon7.tools import ToolRunner

PWSH = shutil.which("pwsh")
pytestmark = pytest.mark.skipif(not PWSH, reason="PowerShell (pwsh) o'rnatilmagan")


@pytest.fixture
def win(monkeypatch, tmp_path):
    """shell modulini Windows deb o'ylashga majburlaymiz, buyruqlar haqiqiy pwsh'da bajariladi."""
    monkeypatch.setattr(shell, "is_windows", lambda: True)
    monkeypatch.setattr(shell, "powershell_exe", lambda: PWSH)
    answers = ["a"]
    r = ToolRunner(Console(file=io.StringIO(), width=120), lambda p: answers.pop(0) if answers else "y",
                   cwd=tmp_path, load_saved_secrets=False, secret_input=lambda p: "MaxfiyQiymat777")
    return r


def run(r, cmd):
    return r("run_command", {"command": cmd, "reason": "", "interactive": False})


def test_success_and_utf8(win):
    res = run(win, "Write-Output 'Salom, ўзбек тили, oʻzbek'")
    assert res["exit_code"] == 0
    assert "Salom, ўзбек тили, oʻzbek" in res["output"]


def test_cd_persists(win, tmp_path):
    (tmp_path / "loyiha").mkdir()
    assert run(win, "Set-Location loyiha")["exit_code"] == 0
    assert win.cwd.name == "loyiha"
    res = run(win, "(Get-Location).Path")
    assert res["output"].strip().endswith("loyiha")


def test_native_command_failure_code(win):
    res = run(win, "pwsh -NoProfile -Command 'exit 7'")
    assert res["exit_code"] == 7


def test_cmdlet_failure_is_nonzero(win):
    res = run(win, "Get-Item yoq-fayl.txt")
    assert res["exit_code"] != 0 and "yoq-fayl.txt" in res["output"]


def test_output_without_newline(win):
    res = run(win, "[Console]::Write('abc')")
    assert res["output"] == "abc"


def test_create_folder_and_file(win, tmp_path):
    res = run(win, "New-Item -ItemType Directory startup | Out-Null; Set-Content startup/README.md 'salom'")
    assert res["exit_code"] == 0
    assert (tmp_path / "startup" / "README.md").read_text().strip() == "salom"


def test_secret_env_var_and_redaction(win):
    win("request_secret", {"name": "DEMO_TOKEN", "prompt": "x", "remember": False})
    res = run(win, "Write-Output \"token=$env:DEMO_TOKEN uzunligi=$($env:DEMO_TOKEN.Length)\"")
    assert "token=****" in res["output"] and "uzunligi=15" in res["output"]
    assert "MaxfiyQiymat777" not in res["output"]


def test_table_output_has_no_color_codes(win):
    res = run(win, "Get-ChildItem")
    assert "\x1b" not in res["output"] and "[32;1m" not in res["output"]
