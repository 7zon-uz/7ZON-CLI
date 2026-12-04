import os
import stat

import pytest

from zon7 import config


@pytest.fixture(autouse=True)
def tmp_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))


def test_defaults():
    cfg = config.load()
    assert cfg["provider"] == "gemini"
    assert cfg["model"] == ""
    assert cfg["lang"] == "uz"


def test_set_and_load():
    config.set_value("lang", "en")
    assert config.load()["lang"] == "en"


def test_invalid_value():
    with pytest.raises(ValueError):
        config.set_value("lang", "de")


def test_unknown_key():
    with pytest.raises(KeyError):
        config.set_value("color", "red")


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_key_file_private():
    config.set_value("gemini_api_key", "AIza-test-123456789")
    mode = stat.S_IMODE(config.config_path().stat().st_mode)
    assert mode == 0o600


def test_mask():
    assert config.mask("sk-ant-abcdefghijklmnop") == "sk-ant-…mnop"
    assert config.mask(None) == "—"


def test_legacy_api_key_migrates():
    config.config_path().parent.mkdir(parents=True, exist_ok=True)
    config.config_path().write_text('{"api_key": "sk-ant-old"}')
    assert config.load()["anthropic_api_key"] == "sk-ant-old"
