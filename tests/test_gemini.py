import json
from contextlib import nullcontext

import pytest

from zon7.common import AIError
from zon7.providers import gemini

CFG = {"provider": "gemini", "model": "", "gemini_api_key": "k"}


def reply(*parts, finish="STOP"):
    return {"candidates": [{"content": {"role": "model", "parts": list(parts)}, "finishReason": finish}]}


def busy(code=503, message="busy", status="UNAVAILABLE"):
    return gemini.GeminiError(code, status, message)


class FakeHTTP:
    """_http_post o'rniga: so'rovlarni yozib boradi, navbatdagi javobni qaytaradi."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, key, body, stream=False):
        self.calls.append({"url": url, "key": key, "body": json.loads(json.dumps(body)), "stream": stream})
        item = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if callable(item):
            item = item(url, body)
        if isinstance(item, Exception):
            raise item
        return iter(item) if stream else item

    def models(self):
        return [c["url"].split("/models/")[1].split(":")[0] for c in self.calls]


def install(monkeypatch, fake):
    monkeypatch.setattr(gemini, "_http_post", fake)
    return fake


# --------------------------------------------------------------------------- ask / stream

def test_suggest_command(monkeypatch):
    fake = install(monkeypatch, FakeHTTP(reply({"text": json.dumps({"command": "ls", "explanation": "x", "risk": "safe"})})))
    assert gemini.suggest_command("list", "OS: mac", "sys", CFG) == {"command": "ls", "explanation": "x", "risk": "safe"}
    call = fake.calls[0]
    assert fake.models() == [gemini.DEFAULT_MODEL] and call["key"] == "k"
    gen = call["body"]["generationConfig"]
    assert gen["responseMimeType"] == "application/json" and "additionalProperties" not in gen["responseJsonSchema"]
    assert call["body"]["systemInstruction"]["parts"][0]["text"] == "sys"


def test_custom_model(monkeypatch):
    fake = install(monkeypatch, FakeHTTP(reply({"text": '{"command":"ls","explanation":"","risk":"safe"}'})))
    gemini.suggest_command("x", "", "", {**CFG, "model": "gemini-4-hydrogen"})
    assert fake.models() == ["gemini-4-hydrogen"]


def test_blocked(monkeypatch):
    install(monkeypatch, FakeHTTP({"promptFeedback": {"blockReason": "SAFETY"}}))
    with pytest.raises(AIError, match="xavfsizlik"):
        gemini.suggest_command("x", "", "", CFG)


def test_bad_json(monkeypatch):
    install(monkeypatch, FakeHTTP(reply({"text": "not json"})))
    with pytest.raises(AIError, match="o'qib bo'lmadi"):
        gemini.suggest_command("x", "", "", CFG)


def test_fallback_on_503(monkeypatch):
    fake = install(monkeypatch, FakeHTTP(busy(), reply({"text": '{"command":"ls","explanation":"","risk":"safe"}'})))
    assert gemini.suggest_command("x", "", "", CFG)["command"] == "ls"
    assert fake.models() == [gemini.DEFAULT_MODEL, gemini.FALLBACK_MODELS[0]]


def test_no_fallback_for_custom_model(monkeypatch):
    install(monkeypatch, FakeHTTP(busy()))
    with pytest.raises(AIError, match="band"):
        gemini.suggest_command("x", "", "", {**CFG, "model": gemini.DEFAULT_MODEL})


def test_stream_and_roles(monkeypatch):
    chunks = [reply({"text": "Sal"}), reply({"text": "om"}), reply({"text": "", "thought": True})]
    fake = install(monkeypatch, FakeHTTP(chunks))
    seen = []
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}, {"role": "user", "content": "again"}]
    assert gemini.stream_answer("sys", history, CFG, seen.append) == "Salom"
    assert seen == ["Sal", "om"]
    assert fake.calls[0]["stream"] and "streamGenerateContent" in fake.calls[0]["url"]
    assert [c["role"] for c in fake.calls[0]["body"]["contents"]] == ["user", "model", "user"]


def test_env_key_wins(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    assert gemini._api_key({"gemini_api_key": "from-config"}) == "from-env"


def test_missing_key(monkeypatch):
    for name in gemini.ENV_KEYS:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(AIError, match="topilmadi"):
        gemini._api_key({})


def test_error_mapping():
    with pytest.raises(AIError, match="kunlik limiti"):
        with gemini.friendly_errors():
            raise gemini.GeminiError(429, "RESOURCE_EXHAUSTED", "quota GenerateRequestsPerDayPerProjectPerModel")
    with pytest.raises(AIError, match="kalit noto'g'ri"):
        with gemini.friendly_errors():
            raise gemini.GeminiError(400, "INVALID_ARGUMENT", "API key not valid.")
    with pytest.raises(AIError, match="Internetga"):
        with gemini.friendly_errors():
            raise ConnectionError("no route")


# --------------------------------------------------------------------------- agent

def test_agent_tool_loop(monkeypatch):
    from zon7.tools import TOOL_SPECS

    call = {"functionCall": {"name": "run_command", "args": {"command": "mkdir x", "reason": "r"}, "id": "c1"},
            "thoughtSignature": "SIG"}
    fake = install(monkeypatch, FakeHTTP(reply(call), reply({"text": "Tayyor: papka yaratildi."})))
    agent = gemini.Agent("sys", CFG, TOOL_SPECS)
    tool_calls, texts = [], []

    def run_tool(name, args):
        tool_calls.append((name, args))
        return {"exit_code": 0, "output": ""}

    agent.send("papka yarat", run_tool, texts.append, nullcontext)
    assert tool_calls == [("run_command", {"command": "mkdir x", "reason": "r"})]
    assert texts == ["Tayyor: papka yaratildi."]
    second = fake.calls[1]["body"]
    assert [c["role"] for c in second["contents"]] == ["user", "model", "user"]
    assert second["contents"][1]["parts"][0]["thoughtSignature"] == "SIG"  # imzo saqlanadi
    fr = second["contents"][2]["parts"][0]["functionResponse"]
    assert fr == {"name": "run_command", "response": {"exit_code": 0, "output": ""}, "id": "c1"}
    decls = second["tools"][0]["functionDeclarations"]
    assert {d["name"] for d in decls} >= {"run_command", "grep", "view_file"}


def test_agent_sends_attachment(monkeypatch):
    call = {"functionCall": {"name": "view_file", "args": {"path": "a.png"}}}
    fake = install(monkeypatch, FakeHTTP(reply(call), reply({"text": "Rasmda logo bor."})))

    class Runner:
        def __init__(self):
            self.files = []

        def __call__(self, name, args):
            self.files.append(("image/png", b"PNGDATA", "/tmp/a.png"))
            return {"attached": True}

        def pop_attachments(self):
            out, self.files = self.files, []
            return out

    texts = []
    gemini.Agent("sys", CFG, []).send("rasmni ko'r", Runner(), texts.append, nullcontext)
    inline = fake.calls[1]["body"]["contents"][2]["parts"][0]["functionResponse"]["parts"][0]["inlineData"]
    assert inline["mimeType"] == "image/png" and inline["data"] == "UE5HREFUQQ=="
    assert texts == ["Rasmda logo bor."]


def test_agent_rolls_back_on_error(monkeypatch):
    install(monkeypatch, FakeHTTP(gemini.GeminiError(400, "INVALID_ARGUMENT", "bad")))
    agent = gemini.Agent("sys", CFG, [])
    with pytest.raises(AIError):
        agent.send("salom", lambda *a: {}, lambda t: None, nullcontext)
    assert agent.contents == []


def test_agent_switches_model_on_quota_and_stays(monkeypatch):
    def respond(url, body):
        if f"/{gemini.DEFAULT_MODEL}:" in url:
            return busy(429, "PerDay quota", "RESOURCE_EXHAUSTED")
        return reply({"text": "ok"})

    fake = install(monkeypatch, FakeHTTP(respond))
    agent = gemini.Agent("sys", CFG, [])
    agent.send("a", lambda *a: {}, lambda t: None, nullcontext)
    agent.send("b", lambda *a: {}, lambda t: None, nullcontext)
    assert fake.models() == [gemini.DEFAULT_MODEL, gemini.FALLBACK_MODELS[0], gemini.FALLBACK_MODELS[0]]


def test_agent_retries_when_all_models_busy(monkeypatch):
    monkeypatch.setattr(gemini, "RETRY_PAUSES", (0, 0))
    n = len(gemini._models(CFG))
    fake = install(monkeypatch, FakeHTTP(*([busy()] * n), reply({"text": "ok"})))
    texts = []
    gemini.Agent("sys", CFG, []).send("a", lambda *a: {}, texts.append, nullcontext)
    assert texts == ["ok"] and len(fake.calls) == n + 1


def test_compress_replaces_history(monkeypatch):
    def respond(url, body):
        assert "Summarize" in body["contents"][-1]["parts"][0]["text"]
        return reply({"text": "Xulosa: papka yaratildi."})

    install(monkeypatch, FakeHTTP(respond))
    agent = gemini.Agent("sys", CFG, [])
    agent.contents = [{"role": r, "parts": [{"text": "x" * 100}]} for r in ("user", "model") * 3]
    assert agent.compress()
    assert len(agent.contents) == 2 and "Xulosa: papka yaratildi." in agent.contents[0]["parts"][0]["text"]
    assert agent.size() < 200


def test_html_400_means_bad_key():
    from zon7.common import AIError
    from zon7.providers import gemini

    with pytest.raises(AIError, match="/key"):
        with gemini.friendly_errors():
            raise gemini.GeminiError(400, "", "<html><title>Error 400 (Bad Request)!!1</title></html> []")


def test_generate_image_falls_back_and_reports_billing(monkeypatch):
    from zon7.common import AIError
    from zon7.providers import gemini

    tried = []

    def fake_post(url, key, body, stream=False):
        tried.append(url.rsplit("/", 1)[1])
        raise gemini.GeminiError(429, "RESOURCE_EXHAUSTED",
                                 'quota [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]')

    monkeypatch.setattr(gemini, "_http_post", fake_post)
    with pytest.raises(AIError, match="BEPUL tarifda"):
        gemini.generate_image({"gemini_api_key": "k" * 30}, "logo")
    assert len(tried) == len(gemini.IMAGE_MODELS)


def test_generate_image_returns_bytes(monkeypatch):
    import base64

    from zon7.providers import gemini

    def fake_post(url, key, body, stream=False):
        assert body["generationConfig"]["imageConfig"]["aspectRatio"] == "16:9"
        return {"candidates": [{"content": {"parts": [{"text": "ok"}, {"inlineData": {
            "mimeType": "image/png", "data": base64.b64encode(b"IMG").decode()}}]}}]}

    monkeypatch.setattr(gemini, "_http_post", fake_post)
    assert gemini.generate_image({"gemini_api_key": "k" * 30}, "logo", "16:9") == (b"IMG", "image/png",
                                                                                  gemini.IMAGE_MODELS[0])


def test_generate_image_paid_rate_limit_waits_and_retries(monkeypatch):
    import base64

    from zon7.providers import gemini

    calls, slept = [], []

    def fake_post(url, key, body, stream=False):
        calls.append(url)
        if len(calls) == 1:
            raise gemini.GeminiError(429, "RESOURCE_EXHAUSTED",
                                     'rate [{"@type": "RetryInfo", "retryDelay": "7s"}]')
        return {"candidates": [{"content": {"parts": [{"inlineData": {
            "mimeType": "image/png", "data": base64.b64encode(b"IMG").decode()}}]}}]}

    monkeypatch.setattr(gemini, "_http_post", fake_post)
    monkeypatch.setattr(gemini, "_sleep", slept.append)
    assert gemini.generate_image({"gemini_api_key": "k" * 30}, "logo")[0] == b"IMG"
    assert slept == [8.0] and len(calls) == 2


def test_generate_image_paid_rate_limit_message(monkeypatch):
    from zon7.common import AIError
    from zon7.providers import gemini

    monkeypatch.setattr(gemini, "_http_post", lambda *a, **k: (_ for _ in ()).throw(
        gemini.GeminiError(429, "RESOURCE_EXHAUSTED", "rate limit")))
    with pytest.raises(AIError, match="pullik tarif"):
        gemini.generate_image({"gemini_api_key": "k" * 30}, "logo")
