"""SVG/HTML dizaynni brauzerda yuqori sifatli PNG'ga render qilish (API va pulsiz).

Kompyuterdagi Chrome / Edge / Chromium / Brave headless rejimda ishlatiladi:
Windows'da Edge doim bor, macOS va Linux'da odatda Chrome bo'ladi.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

RENDER_TIMEOUT = 90

_WINDOWS = [
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe",
]
_MAC = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
]
_NAMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "msedge",
          "brave-browser", "chrome"]


class RenderError(Exception):
    pass


def find_browser() -> str | None:
    env = os.environ.get("ZON7_BROWSER")
    if env and Path(env).exists():
        return env
    system = platform.system()
    candidates = [os.path.expandvars(p) for p in _WINDOWS] if system == "Windows" else []
    if system == "Darwin":
        candidates += _MAC + [str(Path.home() / p.lstrip("/")) for p in _MAC]
    for path in candidates:
        if Path(path).is_file():
            return path
    for name in _NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def wrap(source: str, width: int, height: int) -> str:
    """SVG yoki HTML bo'lagini aniq o'lchamdagi to'liq sahifaga aylantiradi."""
    text = source.strip()
    if text.lower().startswith(("<!doctype", "<html")):
        return text
    return (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"><style>"
        f"html,body{{margin:0;padding:0;width:{width}px;height:{height}px;overflow:hidden;background:transparent}}"
        "body>svg:only-child{display:block;width:100%;height:100%}"
        f"</style></head><body>{text}</body></html>"
    )


def _wait_for_png(proc: subprocess.Popen, shot: Path, timeout: float) -> bool:
    """PNG tayyor bo'lguncha kutadi.

    Windows'da brauzerning yordamchi jarayonlari (crashpad) skrinshotdan keyin ham ochiq qolishi mumkin,
    shuning uchun jarayon tugashini emas, faylning yozilib bo'lishini kuzatamiz.
    """
    deadline = time.monotonic() + timeout
    last_size = -1
    while time.monotonic() < deadline:
        size = shot.stat().st_size if shot.exists() else 0
        if size > 0 and size == last_size:
            return True
        if proc.poll() is not None:
            return shot.exists() and shot.stat().st_size > 0
        last_size = size
        time.sleep(0.3)
    return False


def _attempt(browser: str, page: Path, shot: Path, profile: Path, width: int, height: int, popen,
             timeout: float) -> bool:
    args = [
        browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--mute-audio",
        "--no-first-run", "--no-default-browser-check", "--disable-extensions",
        "--disable-crash-reporter", "--disable-breakpad",
        f"--user-data-dir={profile}",
        "--default-background-color=00000000", "--force-device-scale-factor=1",
        f"--window-size={width},{height}", f"--screenshot={shot}", page.as_uri(),
    ]
    # Windows: brauzerni konsoldan ajratamiz, aks holda chiqish faylga yo'naltirilganda (pytest, `> log.txt`)
    # Edge skrinshotni yozmay osilib qoladi
    extra = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
    proc = popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)
    try:
        return _wait_for_png(proc, shot, timeout)
    finally:
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass


def render_png(source: str, out: Path, width: int, height: int, browser: str | None = None,
               popen=subprocess.Popen, timeout: float = RENDER_TIMEOUT, attempts: int = 2) -> Path:
    """Sahifani headless brauzerda ochib, aniq width x height PNG skrinshot oladi.

    Edge ba'zan (kamdan-kam) skrinshotsiz osilib qoladi: shunda yangi profil bilan yana urinamiz.
    """
    browser = browser or find_browser()
    if not browser:
        raise RenderError("Chrome, Edge yoki Chromium topilmadi.")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="7zon-render-"))
    try:
        page = tmp / "page.html"
        page.write_text(wrap(source, width, height), encoding="utf-8")
        per_try = timeout / attempts
        for n in range(attempts):
            shot = tmp / f"shot{n}.png"
            if _attempt(browser, page, shot, tmp / f"profile{n}", width, height, popen, per_try):
                shutil.copyfile(shot, out)
                return out
        raise RenderError(f"Brauzer rasmni saqlamadi ({Path(browser).name}, {int(timeout)} s).")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
