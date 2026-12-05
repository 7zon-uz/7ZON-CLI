import pytest
from typer.testing import CliRunner

from zon7 import cli, config

runner = CliRunner()


@pytest.fixture(autouse=True)
def tmp_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))


def fake_suggest(command, risk="safe"):
    return lambda *a, **k: {"command": command, "explanation": "Test.", "risk": risk}


def test_version():
    result = runner.invoke(cli.app, ["--version"])
    assert result.exit_code == 0
    assert "7zon" in result.output


def test_ask_print_only(monkeypatch):
    monkeypatch.setattr(cli, "suggest_command", fake_suggest("lsof -i :3000"))
    result = runner.invoke(cli.app, ["ask", "-p", "kim", "3000", "portda"])
    assert result.exit_code == 0
    assert result.output.strip() == "lsof -i :3000"


def test_ask_runs_after_yes(monkeypatch):
    monkeypatch.setattr(cli, "suggest_command", fake_suggest("echo salom"))
    ran = []
    monkeypatch.setattr(cli, "_run", lambda c: ran.append(c) or 0)
    result = runner.invoke(cli.app, ["ask", "salom", "de"], input="y\n")
    assert result.exit_code == 0
    assert ran == ["echo salom"]


def test_ask_cancel(monkeypatch):
    monkeypatch.setattr(cli, "suggest_command", fake_suggest("echo salom"))
    monkeypatch.setattr(cli, "_run", lambda c: pytest.fail("should not run"))
    result = runner.invoke(cli.app, ["ask", "salom"], input="n\n")
    assert result.exit_code == 0


def test_danger_needs_ha(monkeypatch):
    # AI "safe" desa ham mahalliy tekshiruv xavfli deb topadi
    monkeypatch.setattr(cli, "suggest_command", fake_suggest("rm -rf /", risk="safe"))
    monkeypatch.setattr(cli, "_run", lambda c: pytest.fail("should not run"))
    result = runner.invoke(cli.app, ["ask", "-y", "hammasini", "o'chir"], input="y\n")
    assert result.exit_code == 0
    assert "Bekor" in result.output


def test_fix_piped(monkeypatch):
    seen = {}

    def fake_stream(system, messages, cfg):
        seen["content"] = messages[0]["content"]
        return "ok"

    monkeypatch.setattr(cli, "_stream_markdown", fake_stream)
    result = runner.invoke(cli.app, ["fix"], input="ModuleNotFoundError: No module named 'requests'\n")
    assert result.exit_code == 0
    assert "ModuleNotFoundError" in seen["content"]


def test_fix_success_skips(monkeypatch):
    monkeypatch.setattr(cli, "_stream_markdown", lambda *a: pytest.fail("should not call AI"))
    result = runner.invoke(cli.app, ["fix", "--", "echo", "hi"])
    assert result.exit_code == 0
    assert "muvaffaqiyatli" in result.output


def test_config_set_and_show():
    assert runner.invoke(cli.app, ["config", "set", "lang", "ru"]).exit_code == 0
    result = runner.invoke(cli.app, ["config", "show"])
    assert "ru" in result.output
    assert runner.invoke(cli.app, ["config", "set", "lang", "xx"]).exit_code == 1


def test_trim():
    text, trimmed = cli._trim("a" * 100)
    assert not trimmed
    text, trimmed = cli._trim("x" * 50_000)
    assert trimmed and "qisqartirildi" in text


def test_missing_gemini_key_is_friendly(monkeypatch):
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    result = runner.invoke(cli.app, ["explain", "ls"])
    assert result.exit_code == 1
    assert "Gemini API kalit topilmadi" in result.output
    assert "aistudio.google.com" in result.output


def test_missing_claude_key_is_friendly(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    import anthropic

    def boom(*a, **k):
        raise TypeError('"Could not resolve authentication method."')

    monkeypatch.setattr(anthropic, "Anthropic", boom)
    assert runner.invoke(cli.app, ["config", "set", "provider", "claude"]).exit_code == 0
    result = runner.invoke(cli.app, ["explain", "ls"])
    assert result.exit_code == 1
    assert "API kalit topilmadi" in result.output


def test_provider_switch_shows_default_model(monkeypatch):
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    out = runner.invoke(cli.app, ["config", "show"]).output
    assert "gemini-3.6-flash" in out
    runner.invoke(cli.app, ["config", "set", "provider", "claude"])
    out = runner.invoke(cli.app, ["config", "show"]).output
    assert "claude-opus-5-5" in out


def test_set_key_for_provider():
    result = runner.invoke(cli.app, ["config", "set-key"], input="AIza-secret-key-12345\n")
    assert result.exit_code == 0
    from zon7 import config
    assert config.load()["gemini_api_key"] == "AIza-secret-key-12345"


def test_bare_command_shows_logo_and_chat(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    result = runner.invoke(cli.app, [], input="exit\n")
    assert result.exit_code == 0
    assert "████" in result.output
    assert "7ZON CLI" in result.output
    assert "API kalit ulanmagan" in result.output
    assert "Xayr" in result.output


class FakeAgent:
    def __init__(self, *a, **k):
        self.sent = []

    def send(self, text, run_tool, on_text, thinking):
        self.sent.append(text)
        on_text("Javob")


def test_chat_one_turn(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(cli.ai, "make_agent", lambda *a, **k: FakeAgent())
    result = runner.invoke(cli.app, ["chat"], input="salom\nexit\n")
    assert result.exit_code == 0
    assert "7ZON ›" in result.output
    assert "Javob" in result.output


def test_ctrl_c_at_prompt_is_clean(monkeypatch):
    monkeypatch.setattr(cli, "suggest_command", fake_suggest("ls"))

    def interrupt(*a, **k):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.console, "input", interrupt)
    result = runner.invoke(cli.app, ["ask", "fayllar"])
    assert result.exit_code == 130
    assert "Bekor qilindi" in result.output


def test_banner_hides_provider(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    result = runner.invoke(cli.app, [], input="exit\n")
    assert "7ZON AI" in result.output
    assert "Gemini" not in result.output and "gemini" not in result.output


def test_all_prompts_have_identity():
    from zon7 import prompts

    for fn in (prompts.ask_system, prompts.fix_system, prompts.explain_system, prompts.chat_system):
        text = fn("uz")
        assert "7ZON team" in text and "Do not name" in text


class SlashAgent(FakeAgent):
    def __init__(self):
        super().__init__()
        self.cleared = self.compressed = False

    def clear(self):
        self.cleared = True

    def compress(self):
        self.compressed = True
        return True


def test_slash_commands(monkeypatch):
    agent = SlashAgent()
    monkeypatch.setattr(cli.ai, "make_agent", lambda *a, **k: agent)
    result = runner.invoke(cli.app, ["chat"], input="/help\n/clear\n/compress\n/undo\n/yolo\n/memory\n/nimadir\nexit\n")
    out = result.output
    assert result.exit_code == 0
    assert "/compress" in out and agent.cleared and agent.compressed
    assert "Qaytariladigan o'zgarish yo'q" in out and "YOLO" in out and "Noma'lum buyruq" in out
    assert agent.sent == []  # slash buyruqlar AI'ga yuborilmaydi


def test_headless_prompt(monkeypatch):
    agent = FakeAgent()
    made = {}

    def make(system, cfg, specs):
        made["system"] = system
        return agent

    monkeypatch.setattr(cli.ai, "make_agent", make)
    result = runner.invoke(cli.app, ["-p", "papka yarat", "--yolo"])
    assert result.exit_code == 0
    assert agent.sent == ["papka yarat"] and "Javob" in result.output
    assert "████" not in result.output  # logo chiqmaydi
    assert "Headless mode" in made["system"]


# ---------------------------------------------------------------- kalitni chat ichida kiritish

@pytest.mark.parametrize("line,expected", [
    ("7zon config set-key", True),
    ('7zon config set-key "abc"', True),
    ("7ZON Config Set-Key --provider claude", True),
    ("/key", True),
    ("config set-key", False),
    ("kalitni qanday olaman?", False),
])
def test_is_set_key_line(line, expected):
    assert cli._is_set_key_line(line) is expected


def test_has_key(monkeypatch):
    for e in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(e, raising=False)
    assert cli._has_key({"provider": "gemini"}) is False
    assert cli._has_key({"provider": "gemini", "gemini_api_key": "x"}) is True
    monkeypatch.setenv("GEMINI_API_KEY", "y")
    assert cli._has_key({"provider": "gemini"}) is True


def test_prompt_key_saves_hidden(monkeypatch):
    import getpass

    monkeypatch.setattr(cli.menu, "read_secret", lambda prompt="": "  SECRET123_long_test_key_000  ")
    cfg = {"provider": "gemini"}
    assert cli._prompt_key(cfg) is True
    assert cfg["gemini_api_key"] == "SECRET123_long_test_key_000"
    assert config.load()["gemini_api_key"] == "SECRET123_long_test_key_000"


def test_prompt_key_empty(monkeypatch):
    import getpass

    monkeypatch.setattr(cli.menu, "read_secret", lambda prompt="": "")
    cfg = {"provider": "gemini"}
    assert cli._prompt_key(cfg) is False
    assert "gemini_api_key" not in cfg


def test_chat_without_key_points_to_key_command(monkeypatch):
    for e in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(e, raising=False)
    monkeypatch.setattr(cli.ai, "make_agent", lambda *a, **k: FakeAgent())
    result = runner.invoke(cli.app, ["chat"], input="salom\nexit\n")
    assert result.exit_code == 0
    assert "/key" in result.output
    assert "Javob" not in result.output


def test_set_key_typed_inside_chat(monkeypatch):
    import getpass

    for e in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(e, raising=False)
    monkeypatch.setattr(cli.menu, "read_secret", lambda prompt="": "NEWKEY_long_test_key_00000")
    monkeypatch.setattr(cli.ai, "make_agent", lambda *a, **k: FakeAgent())
    result = runner.invoke(cli.app, ["chat"], input="7zon config set-key\nsalom\nexit\n")
    assert result.exit_code == 0
    assert "Kalit saqlandi" in result.output
    assert "Javob" in result.output
    assert "NEWKEY_long_test_key_00000" not in result.output
    assert config.load()["gemini_api_key"] == "NEWKEY_long_test_key_00000"


def test_junk_saved_key_counts_as_missing(monkeypatch):
    for e in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(e, raising=False)
    assert cli._has_key({"provider": "gemini", "gemini_api_key": "\x16"}) is False
