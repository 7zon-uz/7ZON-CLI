"""7ZON logosi: to'q sariq "7" va ostida oq chiziq (terminal uchun piksel uslubida)."""

from __future__ import annotations

import os
from typing import Any

from rich.console import Console
from rich.table import Table
from rich.text import Text

# Logo shakli: "7" o'ng yuqoridan chap pastga qiya tushadi.
# Diagonal chap chetda (0-ustun) tugaydi va oq chiziq aynan shu joydan boshlanib,
# "7" ga yopishgan holda uning yuqori qismi bilan bir xil kenglikda davom etadi.
LOGO_7 = [
    "████████████",
    "        ████",
    "      ████  ",
    "    ████    ",
    "  ████      ",
    "████        ",
]
LOGO_BAR = "████████████"

# Logodagi kabi yorqin sariqdan to'q sariqqa o'tuvchi rang
ORANGE = ["#FFC76B", "#FFBA52", "#FFAC3C", "#F99D27", "#F2901A", "#EA840F"]
WHITE = "#F2F4F8"
NAVY_DIM = "#7C8DB5"


def logo() -> Text:
    text = Text()
    for row, color in zip(LOGO_7, ORANGE):
        text.append(row + "\n", style=f"bold {color}")
    text.append(LOGO_BAR, style=f"bold {WHITE}")
    return text


def status_line(cfg: dict[str, Any], provider_mod: Any) -> Text:
    has_key = any(os.environ.get(n) for n in provider_mod.ENV_KEYS) or bool(
        cfg.get({"gemini": "gemini_api_key", "claude": "anthropic_api_key"}[cfg["provider"]])
    )
    line = Text()
    if has_key:
        line.append("● ", style="bold green")
        line.append("7ZON AI · tayyor", style=NAVY_DIM)
    else:
        line.append("● ", style="bold red")
        line.append("API kalit ulanmagan: ", style=NAVY_DIM)
        line.append("7zon config set-key", style="bold cyan")
    return line


def render(console: Console, version: str, cfg: dict[str, Any], provider_mod: Any) -> None:
    info = Text()
    info.append("\n7ZON CLI", style=f"bold {WHITE}")
    info.append(f" v{version}\n\n", style=NAVY_DIM)
    info.append("Terminaldagi AI yordamchingiz\n", style=ORANGE[1])
    info.append_text(status_line(cfg, provider_mod))

    grid = Table.grid(padding=(0, 4))
    grid.add_column(no_wrap=True)
    grid.add_column()
    grid.add_row(logo(), info)
    console.print()
    console.print(grid)
    console.print()


def tips(console: Console) -> None:
    console.print("[bold]Boshlash uchun:[/]")
    console.print(f"  [{ORANGE[2]}]1.[/] Savolingizni yozing, masalan: [dim]docker konteynerlarni qanday tozalayman?[/]")
    console.print(f"  [{ORANGE[2]}]2.[/] Buyruq kerak bo'lsa: [cyan]7zon ask \"...\"[/]   Xato bo'lsa: [cyan]7zon fix -- <buyruq>[/]")
    console.print(f"  [{ORANGE[2]}]3.[/] Chat buyruqlari: [cyan]/help[/]   Chiqish: [cyan]exit[/] yoki Ctrl+D")
