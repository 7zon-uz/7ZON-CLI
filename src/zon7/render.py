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


def render_png(source: str, out: Path, width: int, height: int, browser: str | None = None,
               run=subprocess.run) -> Path:
    """Sahifani headless brauzerda ochib, aniq width x height PNG skrinshot oladi."""
    browser = browser or find_browser()
    if not browser:
        raise RenderError("Chrome, Edge yoki Chromium topilmadi.")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="7zon-render-") as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(wrap(source, width, height), encoding="utf-8")
        shot = Path(tmp) / "shot.png"
        args = [
            browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--mute-audio",
            "--no-first-run", "--no-default-browser-check", "--disable-extensions",
            f"--user-data-dir={Path(tmp) / 'profile'}",
            "--default-background-color=00000000", "--force-device-scale-factor=1",
            "--virtual-time-budget=4000",  # animatsiya va shriftlar yuklanib bo'lsin
            f"--window-size={width},{height}", f"--screenshot={shot}", page.as_uri(),
        ]
        try:
            proc = run(args, capture_output=True, text=True, timeout=RENDER_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise RenderError("Brauzer render qilishga ulgurmadi (90 s).") from None
        if not shot.exists() or shot.stat().st_size == 0:
            detail = (getattr(proc, "stderr", "") or "").strip().splitlines()[-3:]
            raise RenderError("Brauzer rasmni saqlamadi. " + " ".join(detail))
        shutil.move(str(shot), out)
    return out
