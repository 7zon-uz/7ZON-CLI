"""AI to'g'ri buyruq yozishi uchun muhit haqida qisqa ma'lumot yig'adi."""

from __future__ import annotations

import os
import platform
from pathlib import Path

# Loyiha turini aniqlash uchun belgi fayllar (faqat nomlari yuboriladi, ichi emas)
PROJECT_MARKERS = (
    "package.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb",
    "pyproject.toml", "requirements.txt", "Pipfile", "poetry.lock",
    "go.mod", "Cargo.toml", "pom.xml", "build.gradle", "composer.json",
    "Gemfile", "Dockerfile", "docker-compose.yml", "compose.yaml",
    "Makefile", ".git",
)


TERMUX_NOTE = (
    "Termux notes: install packages with `pkg install -y NAME` (no sudo, no brew, no apt-get with sudo); "
    "open links with `termux-open-url URL`; phone storage is at ~/storage/shared after `termux-setup-storage` "
    "(Downloads: ~/storage/downloads, camera: ~/storage/dcim); clipboard via termux-clipboard-get/set and other "
    "termux-* commands need `pkg install termux-api` plus the Termux:API app."
)


WINDOWS_NOTE = (
    "Windows notes: commands run in PowerShell. Write PowerShell syntax, not bash: join commands with `;` "
    "(Windows PowerShell 5.1 has no `&&`), use $env:NAME for environment variables, New-Item -ItemType Directory, "
    "Get-ChildItem, Remove-Item, Copy-Item, Test-Path, Invoke-WebRequest; open links with `Start-Process URL`; "
    "install software with `winget install --id ID -e --accept-source-agreements --accept-package-agreements`. "
    "Never pass code with quotes to `python -c` (Windows PowerShell strips the inner double quotes and the code "
    "breaks): write the script with write_file into ~/.7zon/scripts and run it with `python PATH`. "
    "The 7ZON venv's tools are in ~/.7zon/venv/Scripts (python.exe, pip.exe), not venv/bin. "
    "Save files from the internet with the download_file tool. The Desktop path is "
    "[Environment]::GetFolderPath('Desktop') (it can be inside OneDrive)."
)


def is_termux() -> bool:
    """Android'dagi Termux ilovasi ichida ishlayaptimi."""
    return bool(os.environ.get("TERMUX_VERSION")) or "com.termux" in os.environ.get("PREFIX", "")


def shell_path() -> str:
    """Buyruqlarni bajarish uchun shell. Android'da /bin/sh yo'q, shuning uchun qidirib topamiz."""
    import shutil

    candidates = [os.environ.get("SHELL", ""), "/bin/sh", shutil.which("bash") or "", shutil.which("sh") or "",
                  os.path.join(os.environ.get("PREFIX", ""), "bin", "sh"), "/system/bin/sh"]
    for path in candidates:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return "/bin/sh"


def detect_shell() -> str:
    if platform.system() == "Windows":
        import shutil

        # 7ZON buyruqlarni aynan shu shell'da bajaradi (zon7.shell)
        return "powershell" if (shutil.which("pwsh") or shutil.which("powershell")) else "cmd"
    return Path(os.environ.get("SHELL", "/bin/sh")).name


def detect_os() -> str:
    if is_termux():
        return "Android (Termux)"
    system = platform.system()
    if system == "Darwin":
        return f"macOS {platform.mac_ver()[0]}".strip()
    if system == "Linux":
        try:
            info = platform.freedesktop_os_release()
            return info.get("PRETTY_NAME", "Linux")
        except OSError:
            return "Linux"
    return f"{system} {platform.release()}"


def project_markers(cwd: Path) -> list[str]:
    return [m for m in PROJECT_MARKERS if (cwd / m).exists()]


def describe(cwd: Path | None = None) -> str:
    cwd = cwd or Path.cwd()
    markers = project_markers(cwd)
    lines = [
        f"OS: {detect_os()}",
        *([TERMUX_NOTE] if is_termux() else []),
        *([WINDOWS_NOTE] if platform.system() == "Windows" else []),
        f"Shell: {detect_shell()}",
        f"Current directory: {cwd.name or cwd}",
        f"Project files here: {', '.join(markers) if markers else 'none detected'}",
    ]
    return "\n".join(lines)
