import os
import pytest

from zon7 import secrets as vault


class FakeKeyring:
    def __init__(self):
        self.store = {}

    def set_password(self, s, k, v):
        self.store[(s, k)] = v

    def get_password(self, s, k):
        return self.store.get((s, k))

    def delete_password(self, s, k):
        self.store.pop((s, k))


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    fake = FakeKeyring()
    monkeypatch.setattr(vault, "_keyring", lambda: fake)
    return fake


def test_roundtrip(isolated):
    assert vault.save("IG_PASS", "x1y2") == "keychain"
    assert vault.names() == ["IG_PASS"]
    assert vault.load_all() == {"IG_PASS": "x1y2"}
    from zon7 import config
    assert "x1y2" not in config.config_path().read_text()  # faylda faqat nom
    assert vault.delete("IG_PASS")
    assert vault.load_all() == {} and vault.names() == []


def test_normalize():
    assert vault.normalize("instagram-password") == "INSTAGRAM_PASSWORD"
    with pytest.raises(vault.SecretError):
        vault.normalize("9x")


@pytest.mark.skipif(os.name == "nt", reason="Windows: chmod 600 yo'q, Credential Manager ishlatiladi")
def test_file_fallback_without_keyring(tmp_path, monkeypatch):
    import os
    import stat

    monkeypatch.setattr(vault, "_keyring", lambda: None)
    monkeypatch.setattr(vault.Path, "home", lambda: tmp_path)
    assert vault.save("TG_TOKEN", "abc123") == "file"
    f = tmp_path / ".7zon" / "secrets.json"
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
    assert vault.load_all() == {"TG_TOKEN": "abc123"}
    assert vault.delete("TG_TOKEN") and vault.load_all() == {}
