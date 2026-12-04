"""Claude (Anthropic) provayderi."""

from __future__ import annotations

import base64
import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import anthropic

from zon7.common import COMMAND_SCHEMA, AIError

DEFAULT_MODEL = "claude-opus-5-5"
ENV_KEYS = ("ANTHROPIC_API_KEY",)
FALLBACK_BETA = "server-side-fallback-2026-07-01"

def make_client(cfg: dict[str, Any]) -> anthropic.Anthropic:
    # Muhit o'zgaruvchisi config'dagi kalitdan ustun turadi
    key = os.environ.get("ANTHROPIC_API_KEY") or cfg.get("anthropic_api_key")
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def _common(cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": cfg["model"] or DEFAULT_MODEL,
        # Xavfsizlik filtri so'rovni rad etsa, server tavsiya etilgan modelda qayta urinadi
        "betas": [FALLBACK_BETA],
        "fallbacks": "default",
    }


@contextmanager
def friendly_errors() -> Iterator[None]:
    try:
        yield
    except anthropic.AuthenticationError:
        raise AIError("API kalit noto'g'ri yoki muddati o'tgan. Yangilash: 7zon config set-key --provider claude") from None
    except anthropic.PermissionDeniedError:
        raise AIError("Bu API kalitga ushbu model uchun ruxsat yo'q.") from None
    except anthropic.NotFoundError:
        raise AIError("Model topilmadi. Tekshiring: 7zon config show") from None
    except anthropic.RateLimitError:
        raise AIError("So'rovlar limiti tugadi. Bir oz kutib, qayta urinib ko'ring.") from None
    except anthropic.BadRequestError as e:
        raise AIError(f"So'rov noto'g'ri: {e.message}") from None
    except anthropic.APIStatusError as e:
        raise AIError(f"Server xatosi ({e.status_code}). Keyinroq qayta urinib ko'ring.") from None
    except anthropic.APIConnectionError:
        raise AIError("Internetga ulanib bo'lmadi. Tarmoqni tekshiring.") from None
    except TypeError as e:
        # SDK hech qanday kalit topa olmaganda TypeError beradi
        if "authentication" in str(e).lower():
            raise AIError("API kalit topilmadi. Sozlash: 7zon config set-key --provider claude") from None
        raise
    except anthropic.AnthropicError as e:
        msg = str(e)
        if "api_key" in msg.lower() or "credential" in msg.lower() or "auth" in msg.lower():
            raise AIError("API kalit topilmadi. Sozlash: 7zon config set-key --provider claude") from None
        raise AIError(msg) from None


def _check_stop(message: Any) -> None:
    if message.stop_reason == "refusal":
        raise AIError("Bu so'rov xavfsizlik qoidalari sabab bajarilmadi.")


def suggest_command(request: str, env: str, system: str, cfg: dict[str, Any]) -> dict[str, str]:
    """So'rovdan bitta shell buyrug'ini yaratadi: {command, explanation, risk}."""
    with friendly_errors():
        client = make_client(cfg)
        message = client.beta.messages.create(
            **_common(cfg),
            max_tokens=16000,
            output_config={
                "effort": cfg["effort"],
                "format": {"type": "json_schema", "schema": COMMAND_SCHEMA},
            },
            system=system,
            messages=[{"role": "user", "content": f"<environment>\n{env}\n</environment>\n\n{request}"}],
        )
    _check_stop(message)
    text = next((b.text for b in message.content if b.type == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise AIError("AI javobini o'qib bo'lmadi. Qayta urinib ko'ring.") from None
    return {k: str(data.get(k, "")) for k in ("command", "explanation", "risk")}


def stream_answer(
    system: str,
    messages: list[dict[str, Any]],
    cfg: dict[str, Any],
    on_text: Callable[[str], None],
) -> str:
    """Javobni oqim (stream) ko'rinishida qaytaradi va to'liq matnni beradi."""
    with friendly_errors():
        client = make_client(cfg)
        with client.beta.messages.stream(
            **_common(cfg),
            max_tokens=64000,
            output_config={"effort": cfg["effort"]},
            system=system,
            messages=messages,
        ) as stream:
            for text in stream.text_stream:
                on_text(text)
            final = stream.get_final_message()
    _check_stop(final)
    return "".join(b.text for b in final.content if b.type == "text")


# --------------------------------------------------------------------------- agent

MAX_STEPS = 25
AUTO_COMPRESS_CHARS = 400_000
SUMMARY_PROMPT = "Summarize our conversation so far for your own future reference: the user's goals and preferences, decisions made, files and paths you touched, commands you ran and their results, accounts or services connected, and what is still left to do. Plain text, under 400 words. Do not call any tool."


class Agent:
    """Suhbat davomida asboblardan foydalanadigan agent (Claude tool use, qo'lda yozilgan tsikl)."""

    def __init__(self, system: str, cfg: dict[str, Any], tool_specs: list[dict[str, Any]]) -> None:
        self.cfg = cfg
        self.system = system
        self.client = None
        self.messages: list[dict[str, Any]] = []
        self.tools = [
            {"name": t["name"], "description": t["description"], "input_schema": t["parameters"], "strict": True}
            for t in tool_specs
        ]

    def size(self) -> int:
        return len(json.dumps(self.messages, default=str, ensure_ascii=False))

    def clear(self) -> None:
        self.messages = []

    def compress(self) -> bool:
        if len(self.messages) < 4:
            return False
        with friendly_errors():
            if self.client is None:
                self.client = make_client(self.cfg)
            response = self.client.beta.messages.create(
                **_common(self.cfg),
                max_tokens=4000,
                output_config={"effort": "low"},
                system=self.system,
                tools=self.tools,
                messages=[*self.messages, {"role": "user", "content": SUMMARY_PROMPT}],
            )
        _check_stop(response)
        summary = "".join(b.text for b in response.content if b.type == "text").strip()
        if not summary:
            return False
        self.messages = [
            {"role": "user", "content": f"Summary of our earlier conversation:\n{summary}"},
            {"role": "assistant", "content": "Tushunarli, shu asosda davom etamiz."},
        ]
        return True

    def send(
        self,
        text: str,
        run_tool: Callable[[str, dict[str, Any]], dict[str, Any]],
        on_text: Callable[[str], None],
        thinking: Callable[[], Any],
    ) -> None:
        if self.size() > AUTO_COMPRESS_CHARS:
            with thinking():
                self.compress()
        start = len(self.messages)
        self.messages.append({"role": "user", "content": text})
        try:
            for _ in range(MAX_STEPS):
                with friendly_errors(), thinking():
                    if self.client is None:
                        self.client = make_client(self.cfg)
                    response = self.client.beta.messages.create(
                        **_common(self.cfg),
                        max_tokens=16000,
                        output_config={"effort": self.cfg["effort"]},
                        system=self.system,
                        tools=self.tools,
                        messages=self.messages,
                    )
                _check_stop(response)
                self.messages.append({"role": "assistant", "content": response.content})
                said = "".join(b.text for b in response.content if b.type == "text" and b.text)
                if said.strip():
                    on_text(said)
                tool_uses = [b for b in response.content if b.type == "tool_use"]
                if response.stop_reason != "tool_use" or not tool_uses:
                    return
                results = []
                for block in tool_uses:
                    result = run_tool(block.name, dict(block.input))
                    content: list[dict[str, Any]] = [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]
                    pop = getattr(run_tool, "pop_attachments", None)
                    for mime, data, _path in (pop() if pop else []):
                        kind = "document" if mime == "application/pdf" else "image"
                        content.append({"type": kind, "source": {
                            "type": "base64", "media_type": mime, "data": base64.b64encode(data).decode(),
                        }})
                    results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": content,
                        "is_error": "error" in result,
                    })
                # Barcha natijalar bitta user xabarida qaytariladi
                self.messages.append({"role": "user", "content": results})
            on_text("_(Juda ko'p qadam bo'ldi, to'xtatdim. Davom etishni xohlasangiz, yozing.)_")
        except BaseException:
            del self.messages[start:]
            raise
