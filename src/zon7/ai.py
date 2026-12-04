"""AI provayderini tanlaydigan qatlam: gemini (standart) yoki claude."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from types import ModuleType
from typing import Any

from zon7.common import COMMAND_SCHEMA, AIError

__all__ = ["AIError", "COMMAND_SCHEMA", "PROVIDERS", "provider", "suggest_command", "stream_answer", "make_agent"]

PROVIDERS = ("gemini", "claude")


def provider(cfg: dict[str, Any]) -> ModuleType:
    name = cfg.get("provider", "gemini")
    if name not in PROVIDERS:
        raise AIError(f"Noma'lum provayder: {name}. Mavjudlari: {', '.join(PROVIDERS)}")
    # Faqat tanlangan provayderning kodi yuklanadi
    try:
        return importlib.import_module(f"zon7.providers.{name}")
    except ImportError:
        raise AIError(
            f"{name} provayderi uchun qo'shimcha paket kerak: pip install '7zon-cli[{name}]'"
        ) from None


def suggest_command(request: str, env: str, system: str, cfg: dict[str, Any]) -> dict[str, str]:
    return provider(cfg).suggest_command(request, env, system, cfg)


def stream_answer(
    system: str,
    messages: list[dict[str, Any]],
    cfg: dict[str, Any],
    on_text: Callable[[str], None],
) -> str:
    return provider(cfg).stream_answer(system, messages, cfg, on_text)


def make_agent(system: str, cfg: dict[str, Any], tool_specs: list[dict[str, Any]]) -> Any:
    """Asboblardan foydalanadigan suhbat agenti (chat rejimi uchun)."""
    return provider(cfg).Agent(system, cfg, tool_specs)
