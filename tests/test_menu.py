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
