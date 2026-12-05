import io
import os

import pytest
from rich.console import Console

from zon7.tools import TOOL_SPECS, ToolRunner


def make_runner(tmp_path, answers):
    answers = list(answers)
    console = Console(file=io.StringIO(), width=100)
    return ToolRunner(console, lambda prompt: answers.pop(0), cwd=tmp_path, secret_input=lambda p: answers.pop(0), load_saved_secrets=False)


def test_specs_are_strict_objects():
    for spec in TOOL_SPECS:
        params = spec["parameters"]
        assert params["additionalProperties"] is False
        assert set(params["required"]) == set(params["properties"])


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell")
def test_run_command_creates_folder_and_keeps_cwd(tmp_path):
    runner = make_runner(tmp_path, ["y", "y"])
    result = runner("run_command", {"command": "mkdir -p startup && cd startup", "reason": "papka"})
    assert result["exit_code"] == 0
    assert (tmp_path / "startup").is_dir()
    assert runner.cwd == (tmp_path / "startup").resolve()
    result = runner("run_command", {"command": "pwd", "reason": "tekshirish"})
    assert result["output"].strip().endswith("startup")


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell")
def test_output_without_trailing_newline(tmp_path):
    runner = make_runner(tmp_path, ["y"])
    result = runner("run_command", {"command": "printf abc", "reason": ""})
    assert result["output"] == "abc"


def test_declined_command_does_not_run(tmp_path):
    runner = make_runner(tmp_path, ["n"])
    result = runner("run_command", {"command": "mkdir nope", "reason": ""})
    assert result.get("declined")
    assert not (tmp_path / "nope").exists()


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell")
def test_always_approve(tmp_path):
    runner = make_runner(tmp_path, ["a"])
    runner("run_command", {"command": "mkdir one", "reason": ""})
    runner("run_command", {"command": "mkdir two", "reason": ""})  # so'ralmaydi
    assert (tmp_path / "one").is_dir() and (tmp_path / "two").is_dir()


def test_danger_needs_ha_even_with_always(tmp_path):
    runner = make_runner(tmp_path, ["a", "y"])
    runner.auto_approve = True
    result = runner("run_command", {"command": "rm -rf /", "reason": ""})
    assert result.get("declined")


def test_write_read_list(tmp_path):
    runner = make_runner(tmp_path, ["y"])
    result = runner("write_file", {"path": "app/main.py", "content": "print('salom')\n"})
    assert result["written"]
    assert (tmp_path / "app" / "main.py").read_text() == "print('salom')\n"
    assert runner("read_file", {"path": "app/main.py"})["content"] == "print('salom')\n"
    assert runner("list_directory", {"path": "."})["entries"] == ["app/"]


def test_write_declined(tmp_path):
    runner = make_runner(tmp_path, ["n"])
    assert runner("write_file", {"path": "x.txt", "content": "a"}).get("declined")
    assert not (tmp_path / "x.txt").exists()


def test_errors_are_returned(tmp_path):
    runner = make_runner(tmp_path, [])
    assert "error" in runner("read_file", {"path": "missing.txt"})
    assert "error" in runner("nope", {})
    assert "error" in runner("read_file", {"wrong": 1})


def test_html_to_text():
    from zon7.tools import html_to_text

    page = "<html><head><title>x</title><script>bad()</script></head><body><h1>Salom</h1><p>Dunyo &amp; biz</p></body></html>"
    text = html_to_text(page)
    assert "bad()" not in text
    assert "Salom" in text and "Dunyo & biz" in text


def test_fetch_url_rejects_non_http(tmp_path):
    runner = make_runner(tmp_path, [])
    assert "error" in runner("fetch_url", {"url": "file:///etc/passwd"})


def test_fetch_url_declined(tmp_path):
    runner = make_runner(tmp_path, ["n"])
    assert runner("fetch_url", {"url": "https://example.com"}).get("declined")


def test_prompt_forbids_secrets_and_is_proactive():
    from zon7 import prompts

    text = prompts.chat_system("uz")
    assert "call request_secret" in text and "Never ask the user to type a secret in the chat" in text
    assert "gh repo list" in text


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell")
def test_interactive_command_runs_attached(tmp_path):
    runner = make_runner(tmp_path, ["y"])
    result = runner("run_command", {"command": "mkdir via-tty && echo tayyor", "reason": "", "interactive": True})
    assert result["exit_code"] == 0
    assert "tayyor" in result["output"]  # interaktiv rejimda ham natija AI'ga boradi
    assert (tmp_path / "via-tty").is_dir()


@pytest.mark.skipif(os.name == "nt", reason="POSIX pty")
def test_interactive_failure_is_visible_and_redacted(tmp_path):
    runner = make_runner(tmp_path, [SECRET, "y"])
    runner("request_secret", {"name": "PW", "prompt": "p", "remember": False})
    result = runner("run_command", {
        "command": 'echo "login failed for $PW: app out of date"; exit 3',
        "reason": "", "interactive": True,
    })
    assert result["exit_code"] == 3
    assert "app out of date" in result["output"] and SECRET not in result["output"]


def test_prompt_teaches_browser_login():
    from zon7 import prompts

    text = prompts.chat_system("uz")
    assert "gh auth login --web" in text and "interactive=true" in text


def test_edit_file(tmp_path):
    f = tmp_path / "app.py"
    f.write_text("a = 1\nb = 2\n")
    runner = make_runner(tmp_path, ["y"])
    assert runner("edit_file", {"path": "app.py", "old_text": "b = 2", "new_text": "b = 3"})["edited"]
    assert f.read_text() == "a = 1\nb = 3\n"


def test_edit_file_errors(tmp_path):
    f = tmp_path / "app.py"
    f.write_text("x\nx\n")
    runner = make_runner(tmp_path, [])
    assert "not found" in runner("edit_file", {"path": "app.py", "old_text": "zzz", "new_text": ""})["error"]
    assert "2 times" in runner("edit_file", {"path": "app.py", "old_text": "x", "new_text": "y"})["error"]
    assert f.read_text() == "x\nx\n"


def test_prompt_zero_setup_and_hidden_passwords():
    from zon7 import prompts

    text = prompts.chat_system("uz")
    assert "Start from zero" in text and "brew install gh" in text
    assert "hidden prompt" in text


def test_interactive_shows_password_notice(tmp_path):
    runner = make_runner(tmp_path, ["n"])
    runner("run_command", {"command": "gh auth login --web", "reason": "", "interactive": True})
    out = runner.console.file.getvalue()
    assert "ko'rinmaydi" in out and "7ZON'ga yuborilmaydi" in out


def test_prompt_handles_services_without_cli():
    from zon7 import prompts

    text = prompts.chat_system("uz")
    assert "Never stop at" in text
    assert "Endi nima qilamiz" in text and "request_secret" in text and "instagram tool (official API)" in text
    assert "never as an opener" in text


SECRET = "S3cr3t-Parol!"


@pytest.mark.skipif(os.name == "nt", reason="POSIX shell")
def test_secret_reaches_command_but_not_ai(tmp_path):
    # 1) yashirin kiritish, 2) buyruqqa ruxsat
    runner = make_runner(tmp_path, [SECRET, "y"])
    res = runner("request_secret", {"name": "my_pass", "prompt": "Parol", "remember": False})
    assert res["name"] == "MY_PASS" and SECRET not in str(res)
    out = runner("run_command", {"command": 'printf %s "$MY_PASS" > seen.txt; echo "parol=$MY_PASS"', "reason": "", "interactive": False})
    assert (tmp_path / "seen.txt").read_text() == SECRET  # buyruq haqiqiy qiymatni oldi
    assert SECRET not in out["output"] and "parol=****" in out["output"]  # AI yashirilganini ko'radi
    assert SECRET not in runner.console.file.getvalue()  # ekranda ham ko'rinmaydi


def test_secret_redacted_in_read_file(tmp_path):
    (tmp_path / ".env").write_bytes(f"TOKEN={SECRET}\n".encode())
    runner = make_runner(tmp_path, [SECRET])
    runner("request_secret", {"name": "TOKEN", "prompt": "Token", "remember": False})
    assert runner("read_file", {"path": ".env"})["content"] == "TOKEN=****\n"


def test_secret_reused_and_cancel(tmp_path):
    runner = make_runner(tmp_path, [SECRET])
    runner("request_secret", {"name": "A_KEY", "prompt": "x", "remember": False})
    again = runner("request_secret", {"name": "A_KEY", "prompt": "x", "remember": False})  # qayta so'ralmaydi
    assert again["available"]

    def cancel(prompt):
        raise KeyboardInterrupt

    r2 = ToolRunner(runner.console, lambda p: "", cwd=tmp_path, secret_input=cancel, load_saved_secrets=False)
    assert r2("request_secret", {"name": "B_KEY", "prompt": "x", "remember": False}).get("declined")


def test_bad_secret_name(tmp_path):
    runner = make_runner(tmp_path, [])
    assert "error" in runner("request_secret", {"name": "1bad name", "prompt": "x", "remember": False})


def test_remember_uses_vault(tmp_path, monkeypatch):
    from zon7 import secrets as vault

    saved = {}
    monkeypatch.setattr(vault, "save", lambda k, v: saved.setdefault(k, v) and "keychain")
    runner = make_runner(tmp_path, [SECRET])
    res = runner("request_secret", {"name": "GH_PAT", "prompt": "x", "remember": True})
    assert res["remembered"] and saved == {"GH_PAT": SECRET}


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_prepare_workspace(tmp_path):
    import stat

    root = ToolRunner.prepare_workspace(tmp_path)
    assert (root / "scripts").is_dir() and (root / "sessions").is_dir()
    assert stat.S_IMODE((root / "sessions").stat().st_mode) == 0o700


def test_prompt_requires_verified_success():
    from zon7 import prompts

    text = prompts.chat_system("uz")
    assert "never say something worked unless the tool output shows it" in text
    assert "Only after the tool output proves the login worked" in text


def test_prompt_keeps_going():
    from zon7 import prompts

    text = prompts.chat_system("uz")
    assert "Keep going until the task is done" in text
    assert "never a reason to stop" in text


def _project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def main():\n    return 'salom'\n")
    (tmp_path / "src" / "util.py").write_text("import os\nTOKEN = os.environ['X']\n")
    (tmp_path / "README.md").write_text("# Demo\nmain() ni ishga tushiring\n")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "junk.py").write_text("def main(): pass\n")
    (tmp_path / "img.bin").write_bytes(b"\0\1\2main")


def test_glob(tmp_path):
    _project(tmp_path)
    runner = make_runner(tmp_path, [])
    res = runner("glob", {"pattern": "**/*.py", "path": "."})
    assert sorted(res["files"]) == ["src/app.py", "src/util.py"]  # node_modules o'tkazib yuborildi
    assert runner("glob", {"pattern": "*.md", "path": "."})["files"] == ["README.md"]


def test_grep(tmp_path):
    _project(tmp_path)
    runner = make_runner(tmp_path, [])
    res = runner("grep", {"pattern": r"def main", "path": ".", "file_glob": "", "ignore_case": False})
    assert res["matches"] == ["src/app.py:1: def main():"]
    res = runner("grep", {"pattern": "MAIN", "path": ".", "file_glob": "*.md", "ignore_case": True})
    assert res["matches"] == ["README.md:2: main() ni ishga tushiring"]
    assert "error" in runner("grep", {"pattern": "(", "path": ".", "file_glob": "", "ignore_case": False})


def test_save_memory_tool(tmp_path):
    runner = make_runner(tmp_path, [SECRET])
    assert runner("save_memory", {"fact": "pnpm ishlatiladi", "scope": "project"})["saved"]
    assert "pnpm ishlatiladi" in (tmp_path / "7ZON.md").read_text()
    runner("request_secret", {"name": "KEY_X", "prompt": "x", "remember": False})
    assert "error" in runner("save_memory", {"fact": f"kalit {SECRET}", "scope": "project"})


def test_view_file_attaches_image_and_pdf(tmp_path):
    (tmp_path / "shot.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    (tmp_path / "doc.pdf").write_bytes(b"%PDF-1.4 fake")
    (tmp_path / "notes.txt").write_text("x")
    runner = make_runner(tmp_path, [])
    assert runner("view_file", {"path": "shot.png"})["attached"]
    assert runner("view_file", {"path": "doc.pdf"})["mime_type"] == "application/pdf"
    assert "error" in runner("view_file", {"path": "notes.txt"})
    files = runner.pop_attachments()
    assert [m for m, _, _ in files] == ["image/png", "application/pdf"]
    assert runner.pop_attachments() == []


def test_undo_restores_edits_and_new_files(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("asl\n")
    runner = make_runner(tmp_path, ["y", "y", "y"])
    runner("edit_file", {"path": "a.txt", "old_text": "asl", "new_text": "yangi"})
    runner("write_file", {"path": "b.txt", "content": "b\n"})
    runner("write_file", {"path": "a.txt", "content": "ustidan\n"})
    assert runner.undo().endswith("a.txt") and f.read_text() == "yangi\n"
    assert runner.undo().endswith("b.txt") and not (tmp_path / "b.txt").exists()
    assert runner.undo().endswith("a.txt") and f.read_text() == "asl\n"
    assert runner.undo() is None


def test_headless_confirm_rules(tmp_path, monkeypatch):
    r = ToolRunner(Console(file=io.StringIO()), lambda p: pytest.fail("must not ask"), cwd=tmp_path,
                   load_saved_secrets=False, headless=True)
    assert r("run_command", {"command": "mkdir a", "reason": "", "interactive": False}).get("declined")
    r.auto_approve = True  # --yolo
    assert r("run_command", {"command": "mkdir a", "reason": "", "interactive": False})["exit_code"] == 0
    assert r("run_command", {"command": "git reset --hard", "reason": "", "interactive": False}).get("declined")
    monkeypatch.setenv("CI_TOKEN", "from-env-123")
    assert r("request_secret", {"name": "CI_TOKEN", "prompt": "x", "remember": False})["available"]
    assert r("request_secret", {"name": "MISSING_TOKEN", "prompt": "x", "remember": False}).get("declined")


def test_edit_preserves_line_endings(tmp_path):
    lf, crlf = tmp_path / "lf.txt", tmp_path / "crlf.txt"
    lf.write_bytes(b"a\nb\nc\n")
    crlf.write_bytes(b"a\r\nb\r\nc\r\n")
    runner = make_runner(tmp_path, ["y", "y", "y"])
    runner("edit_file", {"path": "lf.txt", "old_text": "b", "new_text": "B"})
    runner("edit_file", {"path": "crlf.txt", "old_text": "a\nb", "new_text": "a\nB"})
    assert lf.read_bytes() == b"a\nB\nc\n"
    assert crlf.read_bytes() == b"a\r\nB\r\nc\r\n"
    runner("write_file", {"path": "new.txt", "content": "x\ny\n"})
    assert (tmp_path / "new.txt").read_bytes() == b"x\ny\n"


# ---------------------------------------------------------------- download_file

import http.server  # noqa: E402
import threading  # noqa: E402


@pytest.fixture
def file_server():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path == "/pic.jpg":
                body, ctype = b"\xff\xd8\xff" + b"0" * 2048, "image/jpeg"
            elif self.path == "/page":
                body, ctype = b"<html>hi</html>", "text/html"
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_download_file_saves_into_new_folder(tmp_path, file_server):
    r = make_runner(tmp_path, ["y"])
    out = r("download_file", {"url": f"{file_server}/pic.jpg", "path": "rasul damas/damas_1.jpg"})
    saved = tmp_path / "rasul damas" / "damas_1.jpg"
    assert out["saved"] == str(saved.resolve())
    assert saved.read_bytes().startswith(b"\xff\xd8\xff")
    assert out["content_type"] == "image/jpeg"


def test_download_file_404_says_url_is_made_up(tmp_path, file_server):
    r = make_runner(tmp_path, ["y"])
    out = r("download_file", {"url": f"{file_server}/nope.jpg", "path": "x.jpg"})
    assert "404" in out["error"] and "real URLs" in out["error"]
    assert not (tmp_path / "x.jpg").exists()


def test_download_file_warns_on_html(tmp_path, file_server):
    r = make_runner(tmp_path, ["y"])
    out = r("download_file", {"url": f"{file_server}/page", "path": "p.jpg"})
    assert "warning" in out


def test_child_python_gets_utf8(tmp_path):
    r = make_runner(tmp_path, [])
    env = r._env()
    assert env["PYTHONIOENCODING"] == "utf-8" and env["PYTHONUTF8"] == "1"


# ---------------------------------------------------------------- generate_image

def test_generate_image_saves_and_attaches(tmp_path):
    r = make_runner(tmp_path, ["y"])
    calls = []
    r.image_generator = lambda prompt, ratio: calls.append((prompt, ratio)) or (b"\x89PNG fake", "image/png", "m")
    out = r("generate_image", {"prompt": "premium 3D logo", "path": "app/logo", "aspect_ratio": "1:1"})
    saved = tmp_path / "app" / "logo.png"
    assert out["saved"] == str(saved.resolve())
    assert saved.read_bytes() == b"\x89PNG fake"
    assert calls == [("premium 3D logo", "1:1")]
    assert r.pop_attachments()[0][0] == "image/png"


def test_generate_image_billing_error_is_reported(tmp_path):
    from zon7.common import AIError

    r = make_runner(tmp_path, ["y"])

    def blocked(prompt, ratio):
        raise AIError("Rasm yaratish Google'ning bepul tarifida yopiq")

    r.image_generator = blocked
    out = r("generate_image", {"prompt": "x", "path": "logo.png", "aspect_ratio": "1:1"})
    assert "bepul tarifida" in out["error"]
    assert not (tmp_path / "logo.png").exists()


def test_generate_image_without_key(tmp_path):
    r = make_runner(tmp_path, [])
    out = r("generate_image", {"prompt": "x", "path": "logo.png", "aspect_ratio": "1:1"})
    assert "Gemini API key" in out["error"]
