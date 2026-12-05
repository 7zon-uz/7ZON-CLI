"""7ZON sozlamalari: ~/.config/7zon/config.json (yoki $XDG_CONFIG_HOME/7zon)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "provider": "gemini",  # gemini | claude
    "model": "",  # bo'sh = provayderning standart modeli
    "lang": "uz",  # uz | en | ru
    "effort": "low",  # faqat Claude uchun: low | medium | high | xhigh | max
}

KEY_FIELDS = {"gemini": "gemini_api_key", "claude": "anthropic_api_key"}

ALLOWED: dict[str, tuple[str, ...] | None] = {
    "provider": ("gemini", "claude"),
    "model": None,
    "lang": ("uz", "en", "ru"),
    "effort": ("low", "medium", "high", "xhigh", "max"),
    "gemini_api_key": None,
    "anthropic_api_key": None,
    "secret_names": None,
}


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "7zon"


def config_path() -> Path:
    return config_dir() / "config.json"


def load() -> dict[str, Any]:
    data = dict(DEFAULTS)
    path = config_path()
    if path.exists():
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
            # v0.1.0 dagi eski "api_key" Claude kaliti edi
            if "api_key" in stored and "anthropic_api_key" not in stored:
                stored["anthropic_api_key"] = stored.pop("api_key")
            data.update(stored)
        except (json.JSONDecodeError, OSError):
            pass
    return data


def save(data: dict[str, Any]) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    stored = {k: v for k, v in data.items() if k not in DEFAULTS or v != DEFAULTS[k]}
    path.write_text(json.dumps(stored, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(path, 0o600)  # API kalitni boshqa foydalanuvchilar o'qiy olmasin
    except OSError:
        pass


def set_value(key: str, value: str) -> None:
    if key not in ALLOWED:
        raise KeyError(key)
    allowed = ALLOWED[key]
    if allowed is not None and value not in allowed:
        raise ValueError(f"{key} uchun ruxsat etilgan qiymatlar: {', '.join(allowed)}")
    data = load()
    data[key] = value
    save(data)


_INVISIBLE = {"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\xa0"}


def clean_key(value: str) -> str:
    """Joylangan API kalitdan ortiqcha narsalarni olib tashlaydi.

    Windows'da Ctrl+V ba'zan ko'rinmas belgi (\\x16) qoldiradi; odamlar kalitni qo'shtirnoq
    yoki "GEMINI_API_KEY=" bilan birga joylashi ham mumkin. Bunday kalitni Google rad etadi.
    """
    key = "".join(ch for ch in value if ch.isprintable() and ch not in _INVISIBLE and not ch.isspace())
    if "=" in key and key.split("=", 1)[0].isupper():
        key = key.split("=", 1)[1]  # GEMINI_API_KEY=... -> ...
    return key.strip("\"'`")


def key_problem(key: str) -> str | None:
    """Kalit yaroqsiz ko'rinsa, sababini qaytaradi."""
    if not key:
        return "Kalit bo'sh."
    if not key.isascii():
        return "Kalitda lotin harflari va raqamlardan boshqa belgilar bor. Kalitni qaytadan nusxalang."
    if len(key) < 20:
        return "Kalit juda qisqa. To'liq nusxalanganini tekshiring."
    return None


def mask(secret: str | None) -> str:
    if not secret:
        return "—"
    return secret[:7] + "…" + secret[-4:] if len(secret) > 12 else "****"
