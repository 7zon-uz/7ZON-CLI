"""Buyruqni joriy OS uchun to'g'ri shell'da ishga tushirish argumentlari.

- macOS / Linux / Termux: foydalanuvchi shell'i (bash, zsh, sh) `-c` bilan.
- Windows: PowerShell (pwsh 7 bo'lsa o'sha, aks holda Windows PowerShell 5.1), UTF-8 chiqish bilan.
  PowerShell topilmasa, cmd.exe.

`marker` berilsa, buyruqdan keyin joriy papka `<marker><yo'l>` qatori bilan chiqariladi
(chiqish kodi saqlanadi), shunda `cd` keyingi buyruqlarga ham ta'sir qiladi.
"""

from __future__ import annotations

import os
import platform
import shutil

from zon7 import context


def is_windows() -> bool:
    return platform.system() == "Windows"


def powershell_exe() -> str | None:
    return shutil.which("pwsh") or shutil.which("powershell")


def kind() -> str:
    """AI'ga aytiladigan shell turi: aynan shu shell'da bajariladi."""
    if is_windows():
        return "powershell" if powershell_exe() else "cmd"
    return os.path.basename(context.shell_path())


def argv(command: str, marker: str | None = None, interactive: bool = False, ps: str | None = None,
         windows: bool | None = None) -> list[str]:
    windows = is_windows() if windows is None else windows
    if windows:
        ps = ps if ps is not None else powershell_exe()
        if ps:
            # UTF-8: o'zbek/kirill harflari to'g'ri chiqsin
            # UTF-8 chiqish va rang kodlarisiz oddiy matn (PowerShell 7.2+ da $PSStyle bor)
            script = ("[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                      "$OutputEncoding = [System.Text.Encoding]::UTF8; "
                      "if ($PSStyle) { $PSStyle.OutputRendering = 'PlainText' }; "
                      "$PSNativeCommandArgumentPassing = 'Standard'\n" + command)
            if marker:
                script += (
                    "\n$__7zon_ok = $?"
                    "\n$__7zon_rc = if ($LASTEXITCODE) { $LASTEXITCODE } elseif ($__7zon_ok) { 0 } else { 1 }"
                    f"\nWrite-Output \"{marker}$((Get-Location).Path)\""
                    "\nexit $__7zon_rc"
                )
            flags = ["-NoLogo", "-NoProfile"] + ([] if interactive else ["-NonInteractive"])
            return [ps, *flags, "-ExecutionPolicy", "Bypass", "-Command", script]
        script = command if not marker else f"{command} & echo {marker}%CD%"
        return ["cmd.exe", "/d", "/s", "/c", script]
    script = command
    if marker:
        script = f'{command}\n__7zon_rc=$?\nprintf "{marker}%s\\n" "$PWD"\nexit $__7zon_rc'
    return [context.shell_path(), "-c", script]

