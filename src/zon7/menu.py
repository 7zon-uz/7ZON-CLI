"""Strelkalar (↑/↓) bilan tanlanadigan menyu, qo'shimcha kutubxonalarsiz.

Terminal bo'lmasa (pipe, testlar), oddiy qator kiritishga o'tadi:
raqam (1, 2, 3) yoki qisqa so'z (y, a, n, ha) qabul qilinadi.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Sequence

ORANGE = "\x1b[1;38;2;255;172;60m"
DIM = "\x1b[2m"
RESET = "\x1b[0m"
HIDE_CURSOR, SHOW_CURSOR = "\x1b[?25l", "\x1b[?25h"

Option = tuple[str, set[str]]  # (matn, qatorli rejimdagi qisqa javoblar)


def is_interactive() -> bool:
    if os.environ.get("ZON7_NO_MENU"):
        return False
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


def _read_key() -> str:
    """Bitta tugmani o'qiydi: 'up', 'down', 'enter', 'interrupt', raqam yoki boshqa belgi."""
    if os.name == "nt":
        import msvcrt

        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            return {"H": "up", "P": "down"}.get(msvcrt.getwch(), "")
        return _map_char(ch)

    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = os.read(fd, 1).decode(errors="ignore")
        if ch == "\x1b":
            # Strelkalar ESC [ A / ESC [ B ko'rinishida keladi
            seq = ""
            while len(seq) < 2 and select.select([fd], [], [], 0.05)[0]:
                seq += os.read(fd, 1).decode(errors="ignore")
            return {"[A": "up", "OA": "up", "[B": "down", "OB": "down"}.get(seq, "")
        return _map_char(ch)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _map_char(ch: str) -> str:
    if ch in ("\r", "\n"):
        return "enter"
    if ch in ("\x03", "\x04"):  # Ctrl+C, Ctrl+D
        return "interrupt"
    if ch in ("k", "w"):
        return "up"
    if ch in ("j", "s"):
        return "down"
    return ch


_ansi_ready = False


def enable_windows_ansi() -> None:
    """Windows konsolida ANSI ranglar va kursor buyruqlarini yoqadi (Windows 10+)."""
    global _ansi_ready
    if _ansi_ready or os.name != "nt":
        return
    _ansi_ready = True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    except Exception:
        pass


def select_arrows(title: str, labels: Sequence[str], default: int = 0, danger: bool = False) -> int:
    """Strelkali menyu. Tanlangan variant indeksini qaytaradi."""
    enable_windows_ansi()
    out = sys.stdout
    n = len(labels)
    idx = default
    accent = "\x1b[1;31m" if danger else ORANGE

    def draw(first: bool) -> None:
        if not first:
            out.write(f"\x1b[{n}A")
        for i, label in enumerate(labels):
            out.write("\x1b[2K\r")
            if i == idx:
                out.write(f"  {accent}❯ {label}{RESET}\n")
            else:
                out.write(f"    {DIM}{label}{RESET}\n")
        out.flush()

    out.write(f"\x1b[1m{title}{RESET}  {DIM}(↑/↓ tanlash, Enter tasdiqlash){RESET}\n{HIDE_CURSOR}")
    draw(True)
    try:
        while True:
            key = _read_key()
            if key == "interrupt":
                raise KeyboardInterrupt
            if key == "enter":
                break
            if key == "up":
                idx = (idx - 1) % n
            elif key == "down":
                idx = (idx + 1) % n
            elif key.isdigit() and 1 <= int(key) <= n:
                idx = int(key) - 1
                draw(False)
                break
            else:
                continue
            draw(False)
    finally:
        out.write(SHOW_CURSOR)
        out.flush()
    # Menyuni yig'ib, faqat tanlangan javobni qoldiramiz
    out.write(f"\x1b[{n}A\x1b[J  {accent}✓ {labels[idx]}{RESET}\n")
    out.flush()
    return idx


def choose(
    title: str,
    options: Sequence[Option],
    default: int,
    ask: Callable[[str], str],
    danger: bool = False,
) -> int:
    """Variant tanlatadi. Terminalda strelkali menyu, aks holda qator kiritish.

    Qatorli rejimda: bo'sh javob = default, noma'lum javob = oxirgi variant (rad etish).
    """
    labels = [label for label, _ in options]
    if is_interactive():
        return select_arrows(title, labels, default, danger)
    numbered = " / ".join(f"{i + 1}. {label}" for i, label in enumerate(labels))
    answer = ask(f"{title} ({numbered}): ").strip().lower()
    if not answer:
        return default
    for i, (_, aliases) in enumerate(options):
        if answer == str(i + 1) or answer in aliases:
            return i
    return len(options) - 1
