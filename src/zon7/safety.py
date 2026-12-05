"""Xavfli buyruqlarni aniqlash. AI baholashiga qo'shimcha, mahalliy tekshiruv."""

from __future__ import annotations

import re

LEVELS = ("safe", "caution", "danger")

DANGER_PATTERNS = [
    (r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+(/|~|\$HOME|\*|/\*)(\s|$)", "tizim yoki uy papkasini o'chirish"),
    (r"\bmkfs(\.\w+)?\b", "diskni formatlash"),
    (r"\bdd\b.*\bof=/dev/", "diskka to'g'ridan-to'g'ri yozish"),
    (r">\s*/dev/(sd|nvme|disk|hd)", "diskka to'g'ridan-to'g'ri yozish"),
    (r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:", "fork bomba"),
    (r"\bchmod\s+(-R\s+)?[0-7]*777\s+/(\s|$)", "butun tizimga ruxsat ochish"),
    (r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z|)sh\b", "internetdan skriptni to'g'ridan-to'g'ri ishga tushirish"),
    (r"\bdrop\s+(database|table)\b", "ma'lumotlar bazasini o'chirish"),
    (r"\bgit\s+push\b.*(--force\b|-f\b)", "masofaviy tarixni qayta yozish"),
    (r"\bgit\s+reset\s+--hard\b", "saqlanmagan o'zgarishlarni yo'qotish"),
    (r"\b(shutdown|reboot|halt|poweroff)\b", "kompyuterni o'chirish/qayta yoqish"),
    (r"\bformat\s+[a-zA-Z]:", "diskni formatlash (Windows)"),
    (r"\bRemove-Item\b.*-Recurse\b.*-Force\b", "rekursiv majburiy o'chirish (PowerShell)"),
]

CAUTION_PATTERNS = [
    (r"\bsudo\b", "administrator huquqi bilan"),
    (r"\brm\b", "fayllarni o'chiradi"),
    (r"\bkill(all)?\b|\bpkill\b", "jarayonlarni to'xtatadi"),
    (r"\bchmod\b|\bchown\b", "ruxsatlarni o'zgartiradi"),
    (r"\bmv\b", "fayllarni ko'chiradi yoki ustidan yozadi"),
    (r"(^|[^>=\-])>(?![>=])\s*\S", "faylning ustidan yozadi"),
    (r"\b(npm|pnpm|yarn|pip|brew|apt(-get)?|dnf|pacman)\s+(uninstall|remove|purge)\b", "paketni o'chiradi"),
    (r"\bdocker\s+(system\s+prune|rm|rmi|volume\s+rm)\b", "Docker resurslarini o'chiradi"),
    (r"\bgit\s+(clean|checkout\s+--|restore)\b", "lokal o'zgarishlarni bekor qiladi"),
]


REDIRECT_PATTERN = CAUTION_PATTERNS[5][0]
QUOTED = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")
HARMLESS_REDIRECTS = re.compile(r"(\d*|&)>>?\s*/dev/null\b|\d*>&\d+|<\s*/dev/null\b")


def assess(command: str) -> tuple[str, list[str]]:
    """Buyruqni baholaydi: (daraja, sabablar)."""
    reasons: list[str] = []
    for pattern, reason in DANGER_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            reasons.append(reason)
    if reasons:
        return "danger", reasons
    # Zararsiz yo'naltirishlar (chiqishni yashirish, stderr→stdout) faylni o'zgartirmaydi
    harmless = HARMLESS_REDIRECTS.sub(" ", command)
    # Qo'shtirnoq ichidagi matn (masalan, python -c '...' kodi) yo'naltirish emas: "a > b" taqqoslash, "->" strelka
    unquoted = QUOTED.sub("''", harmless)
    for pattern, reason in CAUTION_PATTERNS:
        text = unquoted if pattern == REDIRECT_PATTERN else harmless
        if re.search(pattern, text, re.IGNORECASE):
            reasons.append(reason)
    return ("caution" if reasons else "safe"), reasons


def stricter(a: str, b: str) -> str:
    """Ikki darajadan qattiqrog'ini qaytaradi."""
    ia = LEVELS.index(a) if a in LEVELS else 1
    ib = LEVELS.index(b) if b in LEVELS else 1
    return LEVELS[max(ia, ib)]
