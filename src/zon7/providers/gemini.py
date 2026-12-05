"""Google Gemini provayderi (standart).

SDK'siz, Python'ning o'z urllib moduli orqali Gemini REST API bilan ishlaydi. Shuning uchun
kompilyatsiya qilinadigan paketlar (pydantic-core, cryptography) kerak emas va 7ZON Termux
(Android), Raspberry Pi va boshqa joylarda ham oson o'rnatiladi.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from zon7 import config
from zon7.common import COMMAND_SCHEMA, AIError

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.6-flash"
# Standart model band (5xx) yoki uning limiti tugagan (429) bo'lsa, navbat bilan shu modellarda urinamiz.
# Bepul tarifda limit har bir model uchun alohida, shuning uchun bir nechta model kunlik limitni oshiradi.
FALLBACK_MODELS = (
    "gemini-3.7-flash",
    "gemini-3.5-flash",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
)
TIMEOUT = 90  # soniya
ENV_KEYS = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
KEY_HINT = "Kalitni https://aistudio.google.com/apikey dan oling va kiriting: 7zon config set-key (7ZON chatining ichida: /key)"
BLOCK_REASONS = ("SAFETY", "PROHIBITED", "BLOCKLIST", "SPII")


class GeminiError(Exception):
    """Gemini API'dan kelgan HTTP xato."""

    def __init__(self, code: int, status: str = "", message: str = "") -> None:
        super().__init__(f"{code} {status} {message}")
        self.code = code
        self.status = status
        self.message = message


# --------------------------------------------------------------------------- transport

def _http_post(url: str, key: str, body: dict[str, Any], stream: bool = False) -> Any:
    """POST so'rov. stream=False: javob dict; stream=True: SSE bo'laklari iteratori."""
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Content-Type": "application/json",
        "x-goog-api-key": key,
        "User-Agent": "7zon-cli",
    })
    try:
        resp = urllib.request.urlopen(req, timeout=TIMEOUT)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw).get("error", {})
        except json.JSONDecodeError:
            err = {}
        # Kvota tafsilotlari (masalan GenerateRequestsPerDay...) xabarga qo'shiladi
        details = json.dumps(err.get("details", []))[:2000]
        raise GeminiError(e.code, err.get("status", ""), f"{err.get('message', raw[:300])} {details}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ConnectionError(str(getattr(e, "reason", e))) from None
    if not stream:
        with resp:
            return json.loads(resp.read().decode("utf-8"))
    return _sse(resp)


def _sse(resp: Any) -> Iterator[dict[str, Any]]:
    with resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("data:"):
                payload = line[5:].strip()
                if payload:
                    yield json.loads(payload)


def _api_key(cfg: dict[str, Any]) -> str:
    for name in ENV_KEYS:
        if os.environ.get(name):
            return os.environ[name]
    # Eski versiyada ortiqcha belgilar bilan saqlangan kalitlar ham ishlasin
    key = config.clean_key(cfg.get("gemini_api_key") or "")
    if not key:
        raise AIError(f"Gemini API kalit topilmadi. {KEY_HINT}")
    return key


def _call(cfg: dict[str, Any], model: str, body: dict[str, Any], stream: bool = False) -> Any:
    method = "streamGenerateContent?alt=sse" if stream else "generateContent"
    return _http_post(f"{API_BASE}/{model}:{method}", _api_key(cfg), body, stream=stream)


def _models(cfg: dict[str, Any]) -> list[str]:
    """Urinish tartibi: foydalanuvchi modeli bo'lsa faqat o'sha, aks holda standart + zaxira."""
    if cfg.get("model"):
        return [cfg["model"]]
    return [DEFAULT_MODEL, *FALLBACK_MODELS]


def _overloaded(e: GeminiError) -> bool:
    """Boshqa modelda urinib ko'rishga arziydimi: band (5xx) yoki shu modelning limiti tugagan (429)."""
    return e.code in (429, 500, 502, 503, 504)


@contextmanager
def friendly_errors() -> Iterator[None]:
    try:
        yield
    except GeminiError as e:
        text = f"{e.status} {e.message}"
        if e.code in (401, 403) or "API_KEY" in text or "API key" in text:
            raise AIError(f"Gemini API kalit noto'g'ri yoki ruxsat yo'q. {KEY_HINT}") from None
        if e.code == 400 and "<html" in e.message.lower():
            # Google sarlavhadagi kalitni o'qiy olmasa JSON emas, HTML qaytaradi
            raise AIError("API kalit noto'g'ri formatda saqlangan (ortiqcha belgilar bor). "
                          "Chat ichida /key deb yozib, kalitni qaytadan kiriting.") from None
        if e.code == 404:
            raise AIError("Model topilmadi. Tekshiring: 7zon config show") from None
        if e.code == 429:
            if "PerDay" in text or "per day" in text.lower() or "quota" in text.lower():
                raise AIError(
                    "Gemini bepul tarifining kunlik limiti barcha modellarda tugadi. Ertaga qayta urinib ko'ring "
                    "yoki AI Studio'da billing ulang: https://aistudio.google.com/usage"
                ) from None
            raise AIError("So'rovlar limiti tugadi. Bir daqiqa kutib, qayta urinib ko'ring.") from None
        if e.code in (503, 504):
            raise AIError(f"Gemini serveri hozir band ({e.code}). Bir daqiqadan keyin qayta urinib ko'ring.") from None
        if e.code >= 500:
            raise AIError(f"Gemini server xatosi ({e.code}). Keyinroq qayta urinib ko'ring.") from None
        raise AIError(f"So'rov noto'g'ri ({e.code}): {e.message[:300]}") from None
    except ConnectionError:
        raise AIError("Internetga ulanib bo'lmadi. Tarmoqni tekshiring.") from None


# --------------------------------------------------------------------------- javobni o'qish

def _candidate_content(response: dict[str, Any]) -> dict[str, Any] | None:
    candidates = response.get("candidates") or []
    return candidates[0].get("content") if candidates else None


def _text(response: dict[str, Any]) -> str:
    content = _candidate_content(response) or {}
    return "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought"))


def _blocked(response: dict[str, Any]) -> bool:
    if (response.get("promptFeedback") or {}).get("blockReason"):
        return True
    for cand in response.get("candidates") or []:
        if any(r in str(cand.get("finishReason", "")) for r in BLOCK_REASONS):
            return True
    return False


def _schema_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in schema.items() if k != "additionalProperties"}


def _user(text: str) -> dict[str, Any]:
    return {"role": "user", "parts": [{"text": text}]}


def _generate_with_fallback(cfg: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    models = _models(cfg)
    for i, model in enumerate(models):
        try:
            return _call(cfg, model, body)
        except GeminiError as e:
            if not (_overloaded(e) and i + 1 < len(models)):
                raise
    raise AssertionError("unreachable")


# --------------------------------------------------------------------------- ask / fix / explain

def suggest_command(request: str, env: str, system: str, cfg: dict[str, Any]) -> dict[str, str]:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [_user(f"<environment>\n{env}\n</environment>\n\n{request}")],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": _schema_for_gemini(COMMAND_SCHEMA),
        },
    }
    with friendly_errors():
        response = _generate_with_fallback(cfg, body)
    if _blocked(response):
        raise AIError("Bu so'rov xavfsizlik qoidalari sabab bajarilmadi.")
    try:
        data = json.loads(_text(response) or "")
    except json.JSONDecodeError:
        raise AIError("AI javobini o'qib bo'lmadi. Qayta urinib ko'ring.") from None
    return {k: str(data.get(k, "")) for k in ("command", "explanation", "risk")}


def stream_answer(
    system: str,
    messages: list[dict[str, Any]],
    cfg: dict[str, Any],
    on_text: Callable[[str], None],
) -> str:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [
            {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
            for m in messages
        ],
    }
    parts: list[str] = []
    last: dict[str, Any] = {}
    with friendly_errors():
        models = _models(cfg)
        for i, model in enumerate(models):
            try:
                for chunk in _call(cfg, model, body, stream=True):
                    last = chunk
                    piece = _text(chunk)
                    if piece:
                        parts.append(piece)
                        on_text(piece)
                break
            except GeminiError as e:
                # Matn chiqa boshlagan bo'lsa, boshqa modelga o'tmaymiz
                if parts or not (_overloaded(e) and i + 1 < len(models)):
                    raise
    if not parts and _blocked(last):
        raise AIError("Bu so'rov xavfsizlik qoidalari sabab bajarilmadi.")
    return "".join(parts)


# --------------------------------------------------------------------------- agent

MAX_STEPS = 25
RETRY_PAUSES = (0, 3, 8)  # soniya: band serverga qayta urinishlar orasidagi kutish
AUTO_COMPRESS_CHARS = 400_000  # taxminan 100k token: shundan oshsa eski suhbat xulosaga aylantiriladi
SUMMARY_PROMPT = (
    "Summarize our conversation so far for your own future reference: the user's goals and preferences, "
    "decisions made, files and paths you touched, commands you ran and their results, accounts or services "
    "connected, and what is still left to do. Plain text, under 400 words. Do not call any tool."
)


class Agent:
    """Suhbat davomida asboblardan foydalanadigan agent (Gemini function calling, REST)."""

    def __init__(self, system: str, cfg: dict[str, Any], tool_specs: list[dict[str, Any]]) -> None:
        self.cfg = cfg
        self.model_index = 0
        self.contents: list[dict[str, Any]] = []
        self.system = system
        self.tools = [{"functionDeclarations": [
            {"name": t["name"], "description": t["description"],
             "parametersJsonSchema": _schema_for_gemini(t["parameters"])}
            for t in tool_specs
        ]}] if tool_specs else []

    def _body(self) -> dict[str, Any]:
        body: dict[str, Any] = {"systemInstruction": {"parts": [{"text": self.system}]}, "contents": self.contents}
        if self.tools:
            body["tools"] = self.tools
        return body

    def _generate(self) -> dict[str, Any]:
        models = _models(self.cfg)
        last_error: GeminiError | None = None
        # Barcha modellar band bo'lsa (5xx), biroz kutib zanjirni yana aylanib chiqamiz
        for attempt, pause in enumerate(RETRY_PAUSES):
            if pause:
                time.sleep(pause)
            # Oxirgi ishlagan modeldan boshlaymiz: limiti tugagan modellarga har qadamda qayta urinmaymiz
            start = self.model_index if attempt == 0 else 0
            last_error = None
            for i in range(start, len(models)):
                try:
                    response = _call(self.cfg, models[i], self._body())
                    self.model_index = i
                    return response
                except GeminiError as e:
                    if not _overloaded(e):
                        raise
                    last_error = e
            # Hammasi faqat limit (429) bo'lsa, kutish foyda bermaydi
            if last_error is not None and last_error.code == 429:
                raise last_error
        assert last_error is not None
        raise last_error

    def size(self) -> int:
        """Suhbat hajmi (belgilar soni, taxminiy; biriktirilgan fayllarsiz)."""
        total = 0
        for content in self.contents:
            for part in content.get("parts", []):
                total += len(part.get("text", ""))
                if "functionCall" in part:
                    total += len(json.dumps(part["functionCall"].get("args", {}), ensure_ascii=False))
                if "functionResponse" in part:
                    total += len(json.dumps(part["functionResponse"].get("response", {}), ensure_ascii=False))
        return total

    def clear(self) -> None:
        self.contents = []

    def compress(self) -> bool:
        """Suhbatni qisqa xulosaga aylantiradi. Muvaffaqiyatli bo'lsa True."""
        if len(self.contents) < 4:
            return False
        self.contents.append(_user(SUMMARY_PROMPT))
        try:
            with friendly_errors():
                response = self._generate()
        finally:
            self.contents.pop()
        summary = _text(response).strip()
        if not summary:
            return False
        self.contents = [
            _user(f"Summary of our earlier conversation:\n{summary}"),
            {"role": "model", "parts": [{"text": "Tushunarli, shu asosda davom etamiz."}]},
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
        start = len(self.contents)
        self.contents.append(_user(text))
        try:
            for _ in range(MAX_STEPS):
                with friendly_errors(), thinking():
                    response = self._generate()
                if _blocked(response) or not response.get("candidates"):
                    raise AIError("Bu so'rov xavfsizlik qoidalari sabab bajarilmadi.")
                content = _candidate_content(response)
                if not content or not content.get("parts"):
                    return
                content.setdefault("role", "model")
                # Modelning javobini to'liq saqlaymiz (thoughtSignature'lar bilan birga)
                self.contents.append(content)
                said = "".join(p.get("text", "") for p in content["parts"] if not p.get("thought"))
                if said.strip():
                    on_text(said)
                calls = [p["functionCall"] for p in content["parts"] if "functionCall" in p]
                if not calls:
                    return
                results = []
                for call in calls:
                    result = run_tool(call.get("name", ""), dict(call.get("args") or {}))
                    response_part: dict[str, Any] = {"name": call.get("name", ""), "response": result}
                    if call.get("id"):
                        response_part["id"] = call["id"]
                    # view_file: rasm/PDF ni asbob natijasiga biriktiramiz, model uni ko'radi
                    pop = getattr(run_tool, "pop_attachments", None)
                    files = pop() if pop else []
                    if files:
                        response_part["parts"] = [
                            {"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode("ascii"),
                                            "displayName": Path(path).name}}
                            for mime, data, path in files
                        ]
                    results.append({"functionResponse": response_part})
                self.contents.append({"role": "user", "parts": results})
            on_text("_(Juda ko'p qadam bo'ldi, to'xtatdim. Davom etishni xohlasangiz, yozing.)_")
        except BaseException:
            # Xato yoki Ctrl+C: tarixni so'rovdan oldingi holatga qaytaramiz
            del self.contents[start:]
            raise


# --------------------------------------------------------------------------- rasm yaratish

IMAGE_MODELS = ("gemini-3-pro-image", "gemini-3.1-flash-image", "gemini-2.5-flash-image")
FREE_TIER_HINT = (
    "Bu API kalit Google'da BEPUL tarifda ishlayapti (Google javobida \"Free Tier\" deb yozilgan), "
    "bepul tarifda esa rasm modellari yopiq. Diqqat: Google AI Pro / Ultra obunasi faqat Gemini ilovasi uchun, "
    "API kalitni pullik qilmaydi. API uchun billing alohida yoqiladi: https://aistudio.google.com/apikey → "
    "kalitingiz turgan loyiha → \"Set up billing\". Pullik loyihadagi boshqa kalitingiz bo'lsa, chatda /key "
    "deb yozib o'shani kiriting."
)
RATE_LIMIT_HINT = "Rasm modellari hozir limitga yetdi (pullik tarif, daqiqalik limit). Bir daqiqadan keyin qayta urinib ko'ring."
MAX_RETRY_WAIT = 60
_sleep = time.sleep  # testlarda almashtiriladi


def _retry_delay(message: str) -> float | None:
    m = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', message)
    return float(m.group(1)) if m else None


def generate_image(cfg: dict[str, Any], prompt: str, aspect_ratio: str = "1:1") -> tuple[bytes, str, str]:
    """Gemini rasm modeli bilan rasm yaratadi: (baytlar, mime, model). Eng sifatli modeldan boshlanadi.

    429 ikki xil bo'ladi: kalit bepul tarifda (javobda "FreeTier") yoki pullik kalitning daqiqalik limiti.
    Ikkinchisida Google aytgan vaqtcha kutib, yana bir marta urinamiz.
    """
    key = _api_key(cfg)
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"], "imageConfig": {"aspectRatio": aspect_ratio}},
    }
    free_tier = rate_limited = False
    last: GeminiError | None = None
    for model in IMAGE_MODELS:
        for attempt in range(2):
            try:
                data = _http_post(f"{API_BASE}/{model}:generateContent", key, body)
            except GeminiError as e:
                last = e
                if e.code == 429:
                    if "FreeTier" in e.message or "free_tier" in e.message:
                        free_tier = True
                        break
                    rate_limited = True
                    delay = _retry_delay(e.message)
                    if attempt == 0 and delay is not None and delay <= MAX_RETRY_WAIT:
                        _sleep(delay + 1)
                        continue
                    break
                if e.code in (404, 500, 502, 503, 504):
                    break
                raise
            for cand in data.get("candidates", []):
                for part in (cand.get("content") or {}).get("parts", []):
                    inline = part.get("inlineData")
                    if inline and inline.get("data"):
                        return base64.b64decode(inline["data"]), inline.get("mimeType", "image/png"), model
            reason = (data.get("candidates") or [{}])[0].get("finishReason", "") or "sabab noma'lum"
            raise AIError(f"Model rasm qaytarmadi ({reason}). So'rovni boshqacha yozib ko'ring.")
    if rate_limited:
        raise AIError(RATE_LIMIT_HINT)
    if free_tier:
        raise AIError(FREE_TIER_HINT)
    raise AIError(f"Rasm yaratib bo'lmadi: {last}")
