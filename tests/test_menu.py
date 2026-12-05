from zon7 import menu

OPTS = [("Ruxsat", {"y"}), ("Barchasiga ruxsat, boshqa so'rama", {"a"}), ("Ruxsat emas", {"n"})]


def test_line_fallback_by_number_alias_and_default(monkeypatch):
    monkeypatch.setattr(menu, "is_interactive", lambda: False)
    assert menu.choose("?", OPTS, 0, ask=lambda p: "2") == 1
    assert menu.choose("?", OPTS, 0, ask=lambda p: "a") == 1
    assert menu.choose("?", OPTS, 0, ask=lambda p: "") == 0
    assert menu.choose("?", OPTS, 0, ask=lambda p: "nimadir") == 2  # noma'lum = rad etish


def test_arrow_navigation(monkeypatch, capsys):
    keys = iter(["down", "down", "up", "enter"])
    monkeypatch.setattr(menu, "_read_key", lambda: next(keys))
    assert menu.select_arrows("?", [o[0] for o in OPTS]) == 1
    assert "✓ Barchasiga ruxsat" in capsys.readouterr().out


def test_arrow_wraps_and_digit_jumps(monkeypatch, capsys):
    keys = iter(["up"])
    monkeypatch.setattr(menu, "_read_key", lambda: next(keys, "3"))
    assert menu.select_arrows("?", ["a", "b", "c"]) == 2


def test_arrow_ctrl_c(monkeypatch, capsys):
    import pytest

    monkeypatch.setattr(menu, "_read_key", lambda: "interrupt")
    with pytest.raises(KeyboardInterrupt):
        menu.select_arrows("?", ["a", "b"])
    assert "\x1b[?25h" in capsys.readouterr().out  # kursor qaytariladi


# ---------------------------------------------------------------- Windows yashirin kiritish

def _run_reader(keys, clip=""):
    from zon7 import menu

    it = iter(keys)
    out = []
    value = menu._read_secret_windows("Kalit: ", lambda: next(it), lambda: clip, out.append)
    return value, "".join(out)


def test_windows_secret_ctrl_v_pastes_clipboard():
    value, shown = _run_reader(["\x16", "\r"], clip="AQ.secret_key_123\r\n")
    assert value == "AQ.secret_key_123"
    assert "secret" not in shown
    assert "•" * len("AQ.secret_key_123") in shown


def test_windows_secret_typed_and_backspace():
    value, shown = _run_reader(["a", "b", "x", "\x08", "c", "\r"])
    assert value == "abc"
    assert "abc" not in shown


def test_windows_secret_right_click_paste_arrives_as_keys():
    value, _ = _run_reader(list("KEY123") + ["\r"])
    assert value == "KEY123"


def test_windows_secret_ctrl_c():
    import pytest

    with pytest.raises(KeyboardInterrupt):
        _run_reader(["a", "\x03"])
