from zon7 import context


def test_markers(tmp_path):
    (tmp_path / "package.json").write_text("{}")
    (tmp_path / ".git").mkdir()
    assert set(context.project_markers(tmp_path)) == {"package.json", ".git"}


def test_describe(tmp_path):
    text = context.describe(tmp_path)
    assert "OS:" in text and "Shell:" in text
    assert "none detected" in text


def test_termux_detection(monkeypatch, tmp_path):
    monkeypatch.setenv("PREFIX", "/data/data/com.termux/files/usr")
    assert context.is_termux()
    text = context.describe(tmp_path)
    assert "Android (Termux)" in text and "pkg install" in text


def test_not_termux(monkeypatch):
    monkeypatch.delenv("TERMUX_VERSION", raising=False)
    monkeypatch.setenv("PREFIX", "/usr/local")
    assert not context.is_termux()


def test_windows_note(monkeypatch, tmp_path):
    import platform as _platform

    monkeypatch.setattr(_platform, "system", lambda: "Windows")
    text = context.describe(tmp_path)
    assert "PowerShell" in text and "no `&&`" in text
