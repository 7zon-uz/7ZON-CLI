"""7ZON CLI — terminalda ishlaydigan AI yordamchi."""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
from typing import Any
import shlex
import subprocess
import sys
import typer
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.text import Text

from zon7 import __version__, ai, banner, config, context, memory, menu, prompts, safety, shell, tools
from zon7 import secrets as vault
from zon7.ai import AIError, stream_answer, suggest_command

app = typer.Typer(
    name="7zon",
    help="7ZON — terminalda ishlaydigan AI yordamchi. Buyruq yozadi, xatolarni tuzatadi, tushuntiradi.",
    add_completion=False,
    rich_markup_mode="rich",
)
config_app = typer.Typer(help="Sozlamalarni ko'rish va o'zgartirish.", no_args_is_help=True)
app.add_typer(config_app, name="config")
secret_app = typer.Typer(help="Parollar va tokenlar (tizim omborida, AI'ga ko'rinmaydi).", no_args_is_help=True)
app.add_typer(secret_app, name="secret")

console = Console()
err = Console(stderr=True)

MAX_OUTPUT_CHARS = 30_000
RISK_STYLE = {"safe": ("green", "✓ xavfsiz"), "caution": ("yellow", "⚠ ehtiyot bo'ling"), "danger": ("red", "✖ XAVFLI")}
EXIT_WORDS = {"exit", "quit", "chiqish", "q", ":q"}


def _choose(title: str, options: list, default: int, danger: bool = False) -> int:
    """Strelkali menyu (terminalda) yoki qatorli javob. Ctrl+C bekor qiladi."""
    try:
        return menu.choose(title, options, default, ask=console.input, danger=danger)
    except (KeyboardInterrupt, EOFError):
        console.print("\n[dim]Bekor qilindi.[/]")
        raise typer.Exit(130)


def _fail(message: str, code: int = 1) -> None:
    err.print(f"[bold red]Xato:[/] {message}")
    raise typer.Exit(code)


def _stream_markdown(system: str, messages: list[dict], cfg: dict) -> str:
    buffer: list[str] = []
    with Live(Markdown(""), console=console, refresh_per_second=12, vertical_overflow="visible") as live:
        def on_text(chunk: str) -> None:
            buffer.append(chunk)
            live.update(Markdown("".join(buffer)))

        return stream_answer(system, messages, cfg, on_text)


def _run(command: str) -> int:
    return subprocess.run(shell.argv(command, interactive=True)).returncode


def _run_capture(command: str) -> tuple[int, str]:
    """Buyruqni ishga tushiradi: chiqishni ekranga ham chiqaradi, ham yig'adi."""
    proc = subprocess.Popen(
        shell.argv(command), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    lines: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        sys.stdout.write(line)
        lines.append(line)
    return proc.wait(), "".join(lines)


def _trim(output: str) -> tuple[str, bool]:
    """Juda uzun loglarning boshi va oxirini qoldiradi (xato odatda oxirida bo'ladi)."""
    if len(output) <= MAX_OUTPUT_CHARS:
        return output, False
    head = output[: MAX_OUTPUT_CHARS // 4]
    tail = output[-(MAX_OUTPUT_CHARS * 3 // 4):]
    return f"{head}\n\n[... {len(output) - len(head) - len(tail)} belgi qisqartirildi ...]\n\n{tail}", True


# --------------------------------------------------------------------------- ask

@app.command()
def ask(
    request: list[str] = typer.Argument(..., help="Nima qilmoqchisiz, oddiy so'zlar bilan."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Xavfsiz buyruqni so'ramasdan bajarish."),
    print_only: bool = typer.Option(False, "--print", "-p", help="Faqat buyruqni chiqarish (skriptlar uchun)."),
) -> None:
    """Tabiiy tildagi so'rovdan terminal buyrug'ini yaratadi va bajaradi.

    Misol: [cyan]7zon ask "3000-portni band qilgan jarayonni o'chir"[/]
    """
    cfg = config.load()
    text = " ".join(request).strip()
    if not text:
        _fail("So'rov bo'sh.")

    try:
        with console.status("[cyan]O'ylayapman...[/]", spinner="dots"):
            result = suggest_command(text, context.describe(), prompts.ask_system(cfg["lang"]), cfg)
    except AIError as e:
        _fail(str(e))

    command = result["command"].strip()
    if not command:
        console.print(Panel(result["explanation"] or "Buni terminal buyrug'i bilan bajarib bo'lmaydi.", border_style="yellow"))
        raise typer.Exit(1)

    if print_only:
        print(command)
        return

    local_level, reasons = safety.assess(command)
    level = safety.stricter(result["risk"], local_level)
    color, label = RISK_STYLE[level]

    body = Text()
    body.append(result["explanation"] + "\n\n")
    body.append(label, style=f"bold {color}")
    if reasons:
        body.append(": " + "; ".join(reasons), style=color)
    console.print(Panel(Syntax(command, "bash", theme="ansi_dark", word_wrap=True), title="[bold]7ZON[/]", border_style=color))
    console.print(body)

    while True:
        if yes and level == "safe":
            break
        if level == "danger":
            if _choose("XAVFLI buyruq. Bajarilsinmi?",
                       [("Bajarish (xavfli!)", {"ha", "yes"}), ("Bekor qilish", {"n", "no"})],
                       default=1, danger=True) != 0:
                console.print("[dim]Bekor qilindi.[/]")
                return
            break
        choice = _choose("Bajarilsinmi?", [
            ("Bajarish", {"y", "yes", "ha", "h"}),
            ("Tahrirlash", {"e", "edit"}),
            ("Bekor qilish", {"n", "no"}),
        ], default=0)
        if choice == 0:
            break
        if choice == 1:
            try:
                edited = _edit(command)
            except (KeyboardInterrupt, EOFError):
                edited = ""
            if not edited.strip():
                console.print("[dim]Bekor qilindi.[/]")
                return
            command = edited.strip()
            level, reasons = safety.assess(command)
            continue
        console.print("[dim]Bekor qilindi.[/]")
        return

    code = _run(command)
    if code != 0:
        console.print(
            f"\n[yellow]Buyruq {code} kodi bilan tugadi.[/] Tahlil qilish uchun: "
            f"[cyan]7zon fix -- {command}[/]"
        )
    raise typer.Exit(code)


def _edit(command: str) -> str:
    try:
        import readline

        readline.set_startup_hook(lambda: readline.insert_text(command))
        try:
            return input("Buyruq: ")
        finally:
            readline.set_startup_hook()
    except ImportError:  # Windows
        console.print(f"[dim]Hozirgi: {command}[/]")
        return input("Buyruq: ")


# --------------------------------------------------------------------------- fix

@app.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def fix(
    ctx: typer.Context,
    force: bool = typer.Option(False, "--force", "-f", help="Buyruq muvaffaqiyatli tugasa ham tahlil qilish."),
) -> None:
    """Xatoni tushuntiradi va yechim beradi.

    Misollar:
      [cyan]7zon fix -- npm run build[/]
      [cyan]python app.py 2>&1 | 7zon fix[/]
    """
    cfg = config.load()
    args = list(ctx.args)

    if args:
        command = shlex.join(args) if len(args) > 1 else args[0]
        console.print(f"[dim]$ {command}[/]")
        code, output = _run_capture(command)
        if code == 0 and not force:
            console.print("\n[green]✓ Buyruq muvaffaqiyatli tugadi, xato yo'q.[/] (Baribir tahlil uchun: --force)")
            return
        header = f"Command: {command}\nExit code: {code}"
    elif not sys.stdin.isatty():
        output = sys.stdin.read()
        header = "Command: (output was piped in; command unknown)"
    else:
        _fail("Buyruq yoki xato matni kerak.\n  7zon fix -- npm run build\n  npm run build 2>&1 | 7zon fix")
        return

    if not output.strip():
        _fail("Tahlil qilish uchun chiqish (output) bo'sh.")

    output, trimmed = _trim(output)
    if trimmed:
        console.print("[dim]Log juda uzun, boshi va oxiri yuborildi.[/]")

    console.print(Panel.fit("[bold]7ZON tahlili[/]", border_style="cyan"))
    content = f"<environment>\n{context.describe()}\n</environment>\n\n{header}\n\n<output>\n{output}\n</output>"
    try:
        _stream_markdown(prompts.fix_system(cfg["lang"]), [{"role": "user", "content": content}], cfg)
    except AIError as e:
        _fail(str(e))


# --------------------------------------------------------------------------- explain

@app.command()
def explain(command: list[str] = typer.Argument(..., help="Tushuntiriladigan buyruq.")) -> None:
    """Buyruq nima qilishini qismlarga bo'lib tushuntiradi.

    Misol: [cyan]7zon explain "tar -xzvf archive.tar.gz -C /opt"[/]
    """
    cfg = config.load()
    text = " ".join(command)
    level, reasons = safety.assess(text)
    if level != "safe":
        color, label = RISK_STYLE[level]
        console.print(f"[{color}]{label}: {'; '.join(reasons)}[/]\n")
    try:
        _stream_markdown(
            prompts.explain_system(cfg["lang"]),
            [{"role": "user", "content": f"<environment>\n{context.describe()}\n</environment>\n\nCommand:\n{text}"}],
            cfg,
        )
    except AIError as e:
        _fail(str(e))


# --------------------------------------------------------------------------- chat

@app.command()
def chat() -> None:
    """AI bilan terminalda suhbat. Chiqish: [cyan]exit[/] yoki Ctrl+D."""
    _chat_session()


def _build_agent(cfg: dict, headless: bool = False, yolo: bool = False) -> tuple[Any, Any]:
    runner = tools.ToolRunner(console, console.input, headless=headless)
    if _gemini_key_available(cfg):
        from zon7.providers import gemini as _gemini

        runner.image_generator = lambda prompt, ratio: _gemini.generate_image(cfg, prompt, ratio)
    runner.auto_approve = yolo
    try:
        tools.ToolRunner.prepare_workspace()
    except OSError:
        pass
    system = (
        prompts.chat_system(cfg["lang"])
        + "\n\nUser environment:\n" + context.describe()
        + f"\nWorking directory (full path): {runner.cwd}\nHome directory: {Path.home()}"
        + "\nThe 7ZON workspace ~/.7zon (scripts/, sessions/ with chmod 700) already exists; do not create it again."
    )
    if headless:
        system += ("\n\nHeadless mode: nobody is watching, so you cannot ask questions. Do the task with sensible "
                   "defaults; actions that need approval are refused unless --yolo was given.")
    remembered = memory.load(runner.cwd)
    if remembered:
        system += "\n\nMemory (facts and project rules saved earlier; follow them):\n" + remembered
    return ai.make_agent(system, cfg, tools.TOOL_SPECS), runner


def _headless(task: str, yolo: bool) -> None:
    cfg = config.load()
    try:
        agent, runner = _build_agent(cfg, headless=True, yolo=yolo)
        agent.send(task, runner, lambda text: console.print(Markdown(text.strip())), lambda: contextlib.nullcontext())
    except AIError as e:
        _fail(str(e))


KEY_ENV = {"gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"), "claude": ("ANTHROPIC_API_KEY",)}
KEY_URL = {"gemini": "https://aistudio.google.com/apikey", "claude": "https://console.anthropic.com"}


def _has_key(cfg: dict[str, Any]) -> bool:
    name = cfg.get("provider", "gemini")
    if any(os.environ.get(e) for e in KEY_ENV.get(name, ())):
        return True
    # Eski versiya ko'rinmas belgini kalit sifatida saqlagan bo'lishi mumkin
    return bool(config.clean_key(cfg.get(config.KEY_FIELDS.get(name, "")) or ""))


def _gemini_key_available(cfg: dict[str, Any]) -> bool:
    return _has_key({**cfg, "provider": "gemini"})


def _is_set_key_line(line: str) -> bool:
    """Chat ichida yozilgan '7zon config set-key' yoki '/key' ni taniydi."""
    words = line.strip().lower().split()
    return words[:1] == ["/key"] or words[:3] == ["7zon", "config", "set-key"]


def _prompt_key(cfg: dict[str, Any], name: str | None = None) -> bool:
    """Kalitni yashirin so'raydi va saqlaydi. Saqlansa True."""
    name = name or cfg.get("provider", "gemini")
    field = config.KEY_FIELDS[name]
    console.print(f"[bold]{name.capitalize()} API kalit[/] kerak. Olish: [cyan]{KEY_URL[name]}[/]\n"
                  "[dim]Kalitni qo'ying (Ctrl+V yoki sichqonchaning o'ng tugmasi) va Enter bosing. "
                  "Kalit ekranda ochiq ko'rinmaydi, bu normal.[/]")
    try:
        key = config.clean_key(menu.read_secret(f"{name.capitalize()} API kalit: "))
    except (EOFError, KeyboardInterrupt):
        console.print()
        return False
    if not key:
        console.print("[yellow]Kalit kiritilmadi.[/]")
        return False
    problem = config.key_problem(key)
    if problem:
        err.print(f"[bold red]Xato:[/] {problem} Qayta urinish: [cyan]/key[/]")
        return False
    config.set_value(field, key)
    cfg[field] = key
    console.print(f"[green]✓ Kalit saqlandi:[/] {config.config_path()}")
    return True


def _chat_session(yolo: bool = False) -> None:
    cfg = config.load()
    try:
        prov = ai.provider(cfg)
    except AIError as e:
        _fail(str(e))
    banner.render(console, __version__, cfg, prov)
    banner.tips(console)
    if not _has_key(cfg) and menu.is_interactive():
        _prompt_key(cfg)
    agent, runner = _build_agent(cfg, yolo=yolo)
    if yolo:
        console.print("[yellow]⚡ YOLO rejimi: oddiy amallar so'ralmaydi (xavfli amallar baribir so'raladi).[/]")
    prefix = f"[bold {banner.ORANGE[2]}]7ZON ›[/]"

    def on_text(text: str) -> None:
        console.print(Markdown(text.strip()))

    def thinking():
        return console.status("[dim]O'ylayapman...[/]", spinner="dots")

    while True:
        try:
            question = console.input("\n[bold green]Siz ›[/] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            break
        if not question:
            continue
        if question.lower() in EXIT_WORDS or question.lower() in ("/exit", "/quit"):
            break
        if _is_set_key_line(question):
            # Foydalanuvchi buyruqni chat ichiga yozdi: kalitni shu yerning o'zida yashirin so'raymiz
            which = "claude" if "claude" in question.lower() else None
            if _prompt_key(cfg, which):
                agent, runner = _build_agent(cfg, yolo=yolo)
            continue
        if question.startswith("/"):
            _slash_command(question, agent, runner, thinking)
            continue
        if not _has_key(cfg):
            err.print("[bold red]Xato:[/] API kalit hali kiritilmagan. Shu yerga [cyan]/key[/] deb yozing.")
            continue
        console.print(prefix)
        try:
            agent.send(question, runner, on_text, thinking)
        except AIError as e:
            err.print(f"[bold red]Xato:[/] {e}")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]To'xtatildi.[/]")
    console.print("[dim]Xayr! 👋[/]")


SLASH_HELP = """[bold]Buyruqlar:[/]
  [cyan]/help[/]      shu ro'yxat
  [cyan]/clear[/]     suhbatni tozalash (yangidan boshlash)
  [cyan]/compress[/]  uzun suhbatni qisqa xulosaga aylantirish
  [cyan]/memory[/]    eslab qolingan faktlar va loyiha qoidalari (7ZON.md)
  [cyan]/undo[/]      7ZON qilgan oxirgi fayl o'zgarishini qaytarish
  [cyan]/key[/]       API kalitni kiritish yoki almashtirish (yashirin)
  [cyan]/yolo[/]      ruxsat so'rashni yoqish/o'chirish (xavfli amallar baribir so'raladi)
  [cyan]/exit[/]      chiqish"""


def _slash_command(line: str, agent: Any, runner: Any, thinking: Any) -> None:
    cmd = line.split()[0].lower()
    if cmd == "/help":
        console.print(SLASH_HELP)
    elif cmd == "/clear":
        agent.clear()
        console.print("[green]✓ Suhbat tozalandi.[/]")
    elif cmd == "/compress":
        try:
            with thinking():
                done = agent.compress()
        except AIError as e:
            err.print(f"[bold red]Xato:[/] {e}")
            return
        console.print("[green]✓ Suhbat xulosaga aylantirildi.[/]" if done else "[dim]Qisqartirish uchun suhbat hali qisqa.[/]")
    elif cmd == "/memory":
        text = memory.load(runner.cwd)
        console.print(Markdown(text) if text else "[dim]Hali hech narsa eslab qolinmagan. Masalan: \"eslab qol: men pnpm ishlataman\"[/]")
        console.print(f"[dim]Fayllar: {memory.global_file()} va {memory.project_file(runner.cwd)}[/]")
    elif cmd == "/undo":
        restored = runner.undo()
        console.print(f"[green]✓ Qaytarildi:[/] {restored}" if restored else "[dim]Qaytariladigan o'zgarish yo'q.[/]")
    elif cmd == "/yolo":
        runner.auto_approve = not runner.auto_approve
        state = "[yellow]YOQILDI[/]: oddiy amallar so'ralmaydi" if runner.auto_approve else "[green]o'chirildi[/]: har amal so'raladi"
        console.print(f"YOLO {state}. Xavfli amallar va Instagram'ga joylash baribir so'raladi.")
    else:
        console.print(f"[yellow]Noma'lum buyruq: {cmd}[/]. Ro'yxat: [cyan]/help[/]")


# --------------------------------------------------------------------------- config

@config_app.command("show")
def config_show() -> None:
    """Joriy sozlamalarni ko'rsatadi."""
    cfg = config.load()
    prov = ai.provider(cfg)
    env_name = next((n for n in prov.ENV_KEYS if os.environ.get(n)), None)
    if env_name:
        key_info = f"{config.mask(os.environ[env_name])} ({env_name})"
    else:
        key_info = config.mask(cfg.get(config.KEY_FIELDS[cfg["provider"]]))
    console.print(f"[bold]Fayl:[/]      {config.config_path()}")
    console.print(f"[bold]provider:[/]  {cfg['provider']}")
    console.print(f"[bold]model:[/]     {cfg['model'] or prov.DEFAULT_MODEL}" + ("" if cfg["model"] else " [dim](standart)[/]"))
    console.print(f"[bold]lang:[/]      {cfg['lang']}")
    if cfg["provider"] == "claude":
        console.print(f"[bold]effort:[/]    {cfg['effort']}")
    console.print(f"[bold]api kalit:[/] {key_info}")


@config_app.command("set")
def config_set(
    key: str = typer.Argument(..., help="provider | model | lang | effort"),
    value: str = typer.Argument(...),
) -> None:
    """Sozlamani o'zgartiradi. Misol: [cyan]7zon config set provider claude[/]"""
    if key.endswith("api_key"):
        _fail("API kalit uchun: 7zon config set-key")
    try:
        config.set_value(key, value)
    except KeyError:
        _fail(f"Noma'lum sozlama: {key}. Mavjudlari: provider, model, lang, effort")
    except ValueError as e:
        _fail(str(e))
    if key == "provider":
        # Boshqa provayderning modeli mos kelmaydi, standartga qaytaramiz
        config.set_value("model", "")
    console.print(f"[green]✓[/] {key} = {value}")


@config_app.command("set-key")
def config_set_key(
    provider: str = typer.Option(None, "--provider", help="gemini | claude (standart: joriy provayder)"),
) -> None:
    """API kalitni saqlaydi. Gemini: aistudio.google.com/apikey · Claude: console.anthropic.com"""
    cfg = config.load()
    name = provider or cfg["provider"]
    if name not in config.KEY_FIELDS:
        _fail("Provayder: gemini yoki claude")
    key = config.clean_key(menu.read_secret(f"{name.capitalize()} API kalit (Ctrl+V yoki o'ng tugma bilan joylang, keyin Enter): "))
    problem = config.key_problem(key)
    if problem:
        _fail(problem)
    config.set_value(config.KEY_FIELDS[name], key)
    console.print(f"[green]✓ Saqlandi:[/] {config.config_path()} (faqat sizga o'qish ruxsati bilan)")


# --------------------------------------------------------------------------- secret

@secret_app.command("add")
def secret_add(name: str = typer.Argument(..., help="Masalan: INSTAGRAM_PASSWORD")) -> None:
    """Maxfiy qiymatni yashirin kiritib, tizim omboriga (Keychain) saqlaydi."""
    try:
        key = vault.normalize(name)
    except vault.SecretError as e:
        _fail(str(e))

    try:
        value = menu.read_secret(f"{key} (ekranda ko'rinmaydi): ")
    except (KeyboardInterrupt, EOFError):
        console.print("\n[dim]Bekor qilindi.[/]")
        raise typer.Exit(130)
    if not value:
        _fail("Qiymat bo'sh.")
    where = vault.save(key, value)
    if not where:
        _fail("Saqlab bo'lmadi.")
    place = "Keychain'ga" if where == "keychain" else f"{vault.secrets_file()} ga (faqat sizga ochiq)"
    console.print(f"[green]✓ {key} {place} saqlandi.[/] 7ZON uni buyruqlarda [cyan]${key}[/] sifatida ishlatadi, qiymatini AI ko'rmaydi.")


@secret_app.command("list")
def secret_list() -> None:
    """Saqlangan maxfiy qiymatlar nomlari (qiymatlarning o'zi ko'rsatilmaydi)."""
    items = vault.names()
    if not items:
        console.print("[dim]Hali hech narsa saqlanmagan. Qo'shish: 7zon secret add NOM[/]")
        return
    for key in items:
        console.print(f"🔐 {key}")


@secret_app.command("remove")
def secret_remove(name: str = typer.Argument(...)) -> None:
    """Maxfiy qiymatni o'chiradi."""
    try:
        key = vault.normalize(name)
    except vault.SecretError as e:
        _fail(str(e))
    if vault.delete(key):
        console.print(f"[green]✓ {key} o'chirildi.[/]")
    else:
        _fail(f"{key} topilmadi.")


# --------------------------------------------------------------------------- root

def _version(value: bool) -> None:
    if value:
        console.print(f"7zon {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def root(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", "-v", callback=_version, is_eager=True, help="Versiyani ko'rsatish."),
    prompt: str = typer.Option(None, "--prompt", "-p", help="Vazifani suhbatsiz bajarish (skript va CI uchun)."),
    yolo: bool = typer.Option(False, "--yolo", help="Oddiy amallar uchun ruxsat so'ramaslik."),
) -> None:
    """Argumentsiz: logo va agent suhbati. -p bilan: bitta vazifani bajarib chiqadi."""
    if ctx.invoked_subcommand is None:
        if prompt:
            _headless(prompt, yolo)
        else:
            _chat_session(yolo)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
