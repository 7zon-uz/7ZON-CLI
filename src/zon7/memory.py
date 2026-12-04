"""Xotira fayllari: 7ZON.md (global va loyiha), shuningdek AGENTS.md / CLAUDE.md / GEMINI.md.

Global:  ~/.7zon/7ZON.md          — foydalanuvchi haqidagi doimiy faktlar
Loyiha:  <loyiha>/7ZON.md          — shu loyiha qoidalari (git ildizi yoki joriy papka)
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

MEMORY_FILE = "7ZON.md"
COMPAT_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")
SECTION = "## 7ZON xotirasi"
MAX_CHARS = 20_000


def global_file(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".7zon" / MEMORY_FILE


def project_root(cwd: Path) -> Path:
    """Git ildizi (bo'lsa), aks holda joriy papka."""
    for folder in (cwd, *cwd.parents):
        if (folder / ".git").exists():
            return folder
    return cwd


def project_file(cwd: Path) -> Path:
    return project_root(cwd) / MEMORY_FILE


def load(cwd: Path, home: Path | None = None) -> str:
    """Tizim ko'rsatmasiga qo'shiladigan xotira matni."""
    parts: list[str] = []
    candidates = [global_file(home)]
    root = project_root(cwd)
    candidates += [root / MEMORY_FILE] + [root / name for name in COMPAT_FILES]
    if cwd != root:
        candidates.append(cwd / MEMORY_FILE)
    seen: set[Path] = set()
    for path in candidates:
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        try:
            text = path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if text:
            parts.append(f"<memory file=\"{path}\">\n{text[:MAX_CHARS]}\n</memory>")
    return "\n\n".join(parts)


def save(fact: str, scope: str, cwd: Path, home: Path | None = None) -> Path:
    path = global_file(home) if scope == "global" else project_file(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if SECTION not in text:
        text = (text.rstrip() + "\n\n" if text.strip() else "# 7ZON\n\n") + SECTION + "\n"
    line = f"- {fact.strip()} _({date.today().isoformat()})_\n"
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text + line, encoding="utf-8")
    return path
