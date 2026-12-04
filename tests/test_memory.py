from zon7 import memory


def test_save_and_load_project_and_global(tmp_path):
    home, proj = tmp_path / "home", tmp_path / "proj"
    (proj / ".git").mkdir(parents=True)
    sub = proj / "src"
    sub.mkdir()
    memory.save("Testlar pytest bilan", "project", sub, home)
    memory.save("Foydalanuvchi ismi Aziz", "global", sub, home)
    (proj / "CLAUDE.md").write_text("Qoida: type hint ishlating")
    text = memory.load(sub, home)
    assert (proj / "7ZON.md").exists()  # git ildizida
    assert "Testlar pytest bilan" in text and "Aziz" in text and "type hint" in text


def test_load_empty(tmp_path):
    assert memory.load(tmp_path, tmp_path / "home") == ""
