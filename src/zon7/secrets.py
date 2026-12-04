"""Maxfiy qiymatlar ombori: parollar, tokenlar, kodlar.

Qiymatlar operatsion tizimning parollar omborida saqlanadi (macOS Keychain, Windows Credential
Manager). Ombor bo'lmagan joyda (Android/Termux, serverlar) ~/.7zon/secrets.json fayliga yoziladi:
faqat egasi o'qiy oladi (600), gh va boshqa CLI'lar tokenlarni shunday saqlaydi.
Sozlamalar faylida faqat nomlar turadi.
AI hech qachon qiymatni ko'rmaydi: buyruqlarda u faqat $NOM ko'rinishida ishlatiladi.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from zon7 import config

SERVICE = "7zon-cli"
NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")


class SecretError(Exception):
    pass


def normalize(name: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_]", "_", name.strip()).upper()
    if not NAME_RE.match(name):
        raise SecretError("Nom lotin harfidan boshlansin va faqat A-Z, 0-9, _ dan iborat bo'lsin (masalan INSTAGRAM_PASSWORD).")
    return name


def _keyring():
    try:
        import keyring

        return keyring
    except ImportError:  # pragma: no cover
        return None


def secrets_file() -> Path:
    return Path.home() / ".7zon" / "secrets.json"


def _file_read() -> dict[str, str]:
    try:
        return json.loads(secrets_file().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _file_write(data: dict[str, str]) -> None:
    path = secrets_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    # Avval faqat egasi o'qiy oladigan qilib yaratamiz, keyin yozamiz
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.chmod(path, 0o600)


def names() -> list[str]:
    return list(config.load().get("secret_names", []))


def save(name: str, value: str) -> str:
    """Qiymatni saqlaydi. Qaytaradi: "keychain", "file" yoki "" (saqlab bo'lmadi)."""
    where = ""
    kr = _keyring()
    if kr is not None:
        try:
            kr.set_password(SERVICE, name, value)
            where = "keychain"
        except Exception:
            where = ""
    if not where:
        try:
            data = _file_read()
            data[name] = value
            _file_write(data)
            where = "file"
        except OSError:
            return ""
    data = config.load()
    stored = list(data.get("secret_names", []))
    if name not in stored:
        stored.append(name)
        data["secret_names"] = stored
        config.save(data)
    return where


def load_all() -> dict[str, str]:
    kr = _keyring()
    result: dict[str, str] = {k: v for k, v in _file_read().items() if k in names()}
    if kr is None:
        return result
    for name in names():
        if name in result:
            continue
        try:
            value = kr.get_password(SERVICE, name)
        except Exception:
            value = None
        if value:
            result[name] = value
    return result


def delete(name: str) -> bool:
    kr = _keyring()
    found = name in names()
    if kr is not None:
        try:
            kr.delete_password(SERVICE, name)
            found = True
        except Exception:
            pass
    stored_file = _file_read()
    if name in stored_file:
        del stored_file[name]
        _file_write(stored_file)
        found = True
    data = config.load()
    data["secret_names"] = [n for n in data.get("secret_names", []) if n != name]
    config.save(data)
    return found
