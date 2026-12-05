"""Agent asboblari: buyruq bajarish, fayl o'qish/yozish, papkani ko'rish.

Har bir o'zgartiruvchi amal (buyruq, fayl yozish) foydalanuvchi tasdig'idan keyin bajariladi.
"""

from __future__ import annotations

import difflib
import html
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax

from zon7 import instagram as ig
from zon7 import memory, menu, render, safety, shell
from zon7 import secrets as vault
from zon7.common import AIError

MAX_OUTPUT_CHARS = 20_000
MAX_READ_BYTES = 200_000
MAX_FETCH_BYTES = 2_000_000
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache",
             "dist", "build", ".next", ".nuxt", "target", ".gradle", ".idea", ".tox", "Pods", ".dart_tool"}
MAX_RESULTS = 200
MAX_GREP_FILE = 2_000_000
MAX_ATTACH_BYTES = 15_000_000
VIEWABLE = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
            ".webp": "image/webp", ".pdf": "application/pdf"}
FETCH_TIMEOUT = 20
DOWNLOAD_TIMEOUT = 60
MAX_DOWNLOAD_BYTES = 100_000_000
CWD_MARKER = "__7ZON_CWD__"
# Rang va kursor kodlari: ekranda axlat bo'lib ko'rinmasin va AI'ga bormasin
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)")

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "run_command",
        "description": (
            "Run a shell command on the user's computer in the current working directory and return its "
            "exit code and output. Use it to create folders, run scripts, install packages, use git, and so on. "
            "The working directory persists between calls, so `cd` works. The user confirms each command."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The exact shell command to run."},
                "reason": {"type": "string", "description": "One short sentence, in the user's language, on what this does."},
                "interactive": {
                    "type": "boolean",
                    "description": (
                        "true for commands the user must interact with: sign-in flows that open the browser or show a "
                        "one-time code (gh auth login --web, gcloud auth login, vercel login, npm login), prompts, "
                        "or editors. The command gets the user's terminal and its output is not captured. "
                        "false for everything else."
                    ),
                },
            },
            "required": ["command", "reason", "interactive"],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_file",
        "description": "Read a text file and return its contents. Paths may be relative to the working directory or start with ~.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "write_file",
        "description": (
            "Create or overwrite a text file with the given full contents. Parent folders are created. "
            "The user confirms before the file is written."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string", "description": "The complete new file contents."},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "request_secret",
        "description": (
            "Ask the user to type a password, passphrase, API token, 2FA code or other secret in a hidden prompt. "
            "You never see the value. It becomes an environment variable for run_command: refer to it as $NAME "
            "(for example in a script read os.environ[\"NAME\"], or `printf %s \"$NAME\" | docker login -u USER --password-stdin`). "
            "Any occurrence of the value in tool output is replaced with ****. If a secret with this name is already "
            "available, it is reused without asking."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "UPPER_SNAKE_CASE variable name, e.g. INSTAGRAM_PASSWORD."},
                "prompt": {"type": "string", "description": "Short label shown to the user, in their language, e.g. \"Instagram paroli\"."},
                "remember": {"type": "boolean", "description": "true to save it in the system keychain for later sessions (tokens, passwords); false for one-time codes."},
            },
            "required": ["name", "prompt", "remember"],
            "additionalProperties": False,
        },
    },
    {
        "name": "edit_file",
        "description": (
            "Change part of an existing text file: replace old_text (copied exactly from the file, unique in it) "
            "with new_text. Read the file first. The user sees the diff and confirms."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_text": {"type": "string", "description": "Exact text to replace; must appear exactly once."},
                "new_text": {"type": "string"},
            },
            "required": ["path", "old_text", "new_text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "instagram",
        "description": (
            "Work with the user's Instagram professional account through Instagram's official API. Actions: "
            "profile (username, followers, media count); media (recent posts with ids, likes, comments); "
            "insights (target_id=media id, text=optional comma-separated metrics); comments (target_id=media id); "
            "reply (target_id=comment id, text=reply); publish (kind=image|reel|story_image|story_video, "
            "source=local file path or public URL, caption); publishing_limit; refresh_token (extend the token 60 days). "
            "Needs the secret INSTAGRAM_ACCESS_TOKEN; if it is missing the result explains how to get it. "
            "Use empty strings for parameters an action does not need."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": [
                    "profile", "media", "insights", "comments", "reply", "publish", "publishing_limit", "refresh_token",
                ]},
                "kind": {"type": "string", "enum": ["", "image", "reel", "story_image", "story_video"]},
                "source": {"type": "string"},
                "caption": {"type": "string"},
                "target_id": {"type": "string"},
                "text": {"type": "string"},
            },
            "required": ["action", "kind", "source", "caption", "target_id", "text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "fetch_url",
        "description": (
            "Download a public web page or HTTP API (GET) and return its text. HTML is converted to plain text. "
            "Use it for documentation, public APIs such as https://api.github.com/..., or checking a site."
        ),
        "parameters": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "Full http(s) URL."}},
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "download_file",
        "description": (
            "Save a file from a public URL (picture, PDF, archive, dataset) to a path on disk. Creates missing "
            "folders. Use only URLs you got from a tool result (an API answer or a page you read); never guess "
            "or make up file URLs. For pictures of a topic use the Wikimedia Commons API with fetch_url first: "
            "https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrsearch=QUERY&gsrnamespace=6"
            "&gsrlimit=20&prop=imageinfo&iiprop=url|mime&iiurlwidth=1280&format=json and then download each "
            "imageinfo thumburl (or url). Check the returned content_type; HTML means it was not the file."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Direct http(s) URL of the file."},
                "path": {"type": "string", "description": "Where to save it, e.g. ~/Desktop/folder/photo1.jpg"},
            },
            "required": ["url", "path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_image",
        "description": (
            "Create a new picture with an image-generation AI and save it: logos, icons, illustrations, banners, "
            "photorealistic or 3D renders. Use it whenever the user wants a picture to be made (a logo, a "
            "premium/3D/realistic image); never draw such pictures with code shapes. Write a detailed English "
            "prompt: subject, style (e.g. photorealistic 3D render, PBR materials, studio lighting, soft shadows, "
            "reflections), colours, composition, background, and the exact text to show in quotes. After saving, "
            "look at the result (it is attached for you) and regenerate with a better prompt if it is not good."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Detailed English description of the picture."},
                "path": {"type": "string", "description": "Where to save, e.g. ~/Desktop/app/logo.png"},
                "aspect_ratio": {"type": "string", "enum": ["1:1", "16:9", "9:16", "4:3", "3:4"],
                                 "description": "1:1 for logos and icons."},
            },
            "required": ["prompt", "path", "aspect_ratio"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_image",
        "description": (
            "Draw a picture yourself as SVG or HTML/CSS and render it to a PNG with the computer's browser (free, no "
            "API). Use it for logos, app icons, banners, posters and cards when generate_image is not available or "
            "the user wants a designed graphic. Aim for premium, realistic results, never flat clip-art:\n"
            "- Depth: build each main shape from layers: a 3-5 stop base gradient (dark to light), a light bevel edge "
            "on the lit side, an inner shadow on the far side, a soft white specular highlight (radial gradient, "
            "low opacity) and a blurred cast shadow under it (feGaussianBlur).\n"
            "- Gold/metal: stops like #5c3608 #a8721c #e8b94a #fff1b8 #c58d2a #6e4210; emboss with "
            "feSpecularLighting/feDiffuseLighting and fePointLight; add feTurbulence grain at 3-6% opacity.\n"
            "- Glass/crystal: every facet gets its own gradient and lightness, thin white edge lines at 40-70% "
            "opacity, reflections and a glow.\n"
            "- One key light (top-left), a rim light on the opposite edge, ambient occlusion where parts meet.\n"
            "- Background: rich radial gradient with vignette and a soft glow behind the emblem, not a flat fill.\n"
            "- Text: clean geometric font ('Montserrat','Segoe UI','Helvetica Neue',Arial), letter-spacing, "
            "metallic gradient fill, subtle shadow, fully inside the canvas, never overlapping the emblem; no "
            "filler text the user did not ask for.\n"
            "- Composition: centered, about 12% margins, balanced.\n"
            "The PNG is attached for you after rendering: look at it critically and render again with improvements "
            "(at least one refinement pass for logos). The source is saved next to the PNG."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Complete SVG (<svg ...>) or HTML document."},
                "path": {"type": "string", "description": "PNG path, e.g. ~/Desktop/app/logo.png"},
                "width": {"type": "integer", "description": "Pixels, e.g. 1024 (max 4096)."},
                "height": {"type": "integer", "description": "Pixels, e.g. 1024 (max 4096)."},
            },
            "required": ["source", "path", "width", "height"],
            "additionalProperties": False,
        },
    },
    {
        "name": "glob",
        "description": (
            "Find files by name pattern, newest first, e.g. \"**/*.py\", \"src/**/*.tsx\", \"*.md\". "
            "Skips .git, node_modules, virtualenvs, caches and build folders."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
                "path": {"type": "string", "description": "Folder to search in; \".\" for the working directory."},
            },
            "required": ["pattern", "path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "grep",
        "description": (
            "Search file contents with a regular expression and return matching lines as file:line: text. "
            "Use it to find where something is defined or used. Skips binary files and the same folders as glob."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regular expression (Python syntax)."},
                "path": {"type": "string", "description": "Folder or file; \".\" for the working directory."},
                "file_glob": {"type": "string", "description": "Only files matching this, e.g. \"*.py\"; empty for all."},
                "ignore_case": {"type": "boolean"},
            },
            "required": ["pattern", "path", "file_glob", "ignore_case"],
            "additionalProperties": False,
        },
    },
    {
        "name": "save_memory",
        "description": (
            "Remember a lasting fact or preference for future sessions (for example the user's name, preferred "
            "language or tools, project conventions). scope=global for facts about the user, project for this "
            "project's rules. Save only when the user asks you to remember something or states a clear lasting preference."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "fact": {"type": "string", "description": "One short sentence."},
                "scope": {"type": "string", "enum": ["global", "project"]},
            },
            "required": ["fact", "scope"],
            "additionalProperties": False,
        },
    },
    {
        "name": "view_file",
        "description": (
            "Look at an image (png, jpg, gif, webp) or a PDF so you can see it: screenshots, designs, photos, "
            "scanned documents, error screenshots. The file is attached to the tool result for you to read."
        ),
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_directory",
        "description": "List files and folders in a directory (default: the working directory).",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Directory path; use \".\" for the working directory."}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
]


def _trim(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    head, tail = text[: MAX_OUTPUT_CHARS // 4], text[-(MAX_OUTPUT_CHARS * 3 // 4):]
    return f"{head}\n[... {len(text) - len(head) - len(tail)} chars omitted ...]\n{tail}"


class ToolRunner:
    """Asboblarni bajaradi va foydalanuvchidan ruxsat so'raydi."""

    def __init__(
        self,
        console: Console,
        ask: Callable[[str], str],
        cwd: Path | None = None,
        secret_input: Callable[[str], str] | None = None,
        load_saved_secrets: bool = True,
        headless: bool = False,
    ) -> None:
        self.headless = headless  # -p rejimi: savol berib bo'lmaydi
        self.console = console
        self.ask = ask  # oddiy qator kiritish (menyu terminal bo'lmaganda ishlatadi)
        self.secret_input = secret_input or menu.read_secret  # yashirin kiritish: yozilgan belgilar ekranda ko'rinmaydi
        self.cwd = (cwd or Path.cwd()).resolve()
        self.auto_approve = False  # "Barchasiga ruxsat" tanlangandan keyin xavfli bo'lmagan amallar so'ralmaydi
        # Maxfiy qiymatlar: faqat shu jarayon xotirasida va buyruqlar muhitida, AI'ga hech qachon bormaydi
        self.secrets: dict[str, str] = vault.load_all() if load_saved_secrets else {}
        self.checkpoints: list[tuple[Path, bytes | None]] = []  # /undo uchun: (fayl, oldingi holati yoki None)
        self.attachments: list[tuple[str, bytes, str]] = []  # (mime, baytlar, yo'l) — model ko'radigan fayllar
        self.instagram_http: Any = ig.default_http  # testlarda almashtiriladi
        self.temp_upload: Any = ig.upload_temp
        # (prompt, nisbat) -> (baytlar, mime, model); cli Gemini kaliti bilan ulaydi
        self.image_generator: Callable[[str, str], tuple[bytes, str, str]] | None = None

    @staticmethod
    def prepare_workspace(home: Path | None = None) -> Path:
        """~/.7zon: yordamchi skriptlar va login sessiyalari uchun (sessiyalar faqat egasiga ochiq)."""
        root = (home or Path.home()) / ".7zon"
        for sub in ("scripts", "sessions"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(root, 0o700)
            os.chmod(root / "sessions", 0o700)
        except OSError:
            pass
        return root

    def _env(self) -> dict[str, str]:
        env = dict(os.environ)
        # Windows'da Python skriptlari emoji/o'zbekcha matnni cp1251 bilan chiqara olmay yiqiladi
        env.setdefault("PYTHONIOENCODING", "utf-8")
        env.setdefault("PYTHONUTF8", "1")
        env.update(self.secrets)
        return env

    def redact(self, text: str) -> str:
        for value in sorted(self.secrets.values(), key=len, reverse=True):
            if len(value) >= 3:
                text = text.replace(value, "****")
        return text

    def _redact_obj(self, obj: Any) -> Any:
        if isinstance(obj, str):
            return self.redact(obj)
        if isinstance(obj, dict):
            return {k: self._redact_obj(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._redact_obj(v) for v in obj]
        return obj

    # ------------------------------------------------------------------ helpers

    def _path(self, raw: str) -> Path:
        p = Path(os.path.expanduser(raw or "."))
        return (p if p.is_absolute() else self.cwd / p).resolve()

    def _confirm(self, level: str, allow_always: bool = True) -> bool:
        if self.headless:
            # Odam yo'q: faqat --yolo bilan, faqat xavfsiz/ehtiyotli amallar bajariladi
            ok = self.auto_approve and allow_always and level != "danger"
            if not ok:
                self.console.print("[yellow]⏭  Headless rejim: bu amal ruxsatsiz bajarilmadi.[/]")
            return ok
        if level == "danger":
            # Xavfli amal: "doim ruxsat" yo'q, standart tanlov — rad etish
            choice = menu.choose(
                "XAVFLI amal. Bajarilsinmi?",
                [("Ruxsat (xavfli!)", {"ha", "yes"}), ("Ruxsat emas", {"n", "no", "yo'q"})],
                default=1, ask=self.ask, danger=True,
            )
            return choice == 0
        if self.auto_approve and allow_always:
            return True
        options = [("Ruxsat", {"y", "yes", "ha", "h"})]
        if allow_always:
            options.append(("Barchasiga ruxsat, boshqa so'rama", {"a", "always", "doim"}))
        options.append(("Ruxsat emas", {"n", "no", "yo'q"}))
        choice = menu.choose("Ruxsat berasizmi?", options, default=0, ask=self.ask)
        label = options[choice][0]
        if label.startswith("Barchasiga"):
            self.auto_approve = True
            return True
        return label == "Ruxsat"

    # ------------------------------------------------------------------ dispatch

    def __call__(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        handler = {
            "run_command": self.run_command,
            "read_file": self.read_file,
            "write_file": self.write_file,
            "list_directory": self.list_directory,
            "fetch_url": self.fetch_url,
            "download_file": self.download_file,
            "generate_image": self.generate_image,
            "render_image": self.render_image,
            "edit_file": self.edit_file,
            "request_secret": self.request_secret,
            "instagram": self.instagram,
            "glob": self.glob,
            "grep": self.grep,
            "save_memory": self.save_memory,
            "view_file": self.view_file,
        }.get(name)
        if handler is None:
            return {"error": f"Unknown tool: {name}"}
        try:
            result = handler(**args)
        except TypeError as e:
            result = {"error": f"Bad arguments for {name}: {e}"}
        except OSError as e:
            result = {"error": f"{type(e).__name__}: {e}"}
        # AI'ga qaytadigan hamma narsadan maxfiy qiymatlarni olib tashlaymiz
        return self._redact_obj(result)

    # ------------------------------------------------------------------ tools

    def run_command(self, command: str, reason: str = "", interactive: bool = False) -> dict[str, Any]:
        command = command.strip()
        if not command:
            return {"error": "Empty command."}
        level, reasons = safety.assess(command)
        color = {"safe": "green", "caution": "yellow", "danger": "red"}[level]
        self.console.print(Panel(
            Syntax(command, "bash", theme="ansi_dark", word_wrap=True),
            title="[bold]⚡ Buyruq[/]", subtitle=reason or None, border_style=color,
        ))
        if reasons:
            self.console.print(f"[{color}]⚠ {'; '.join(reasons)}[/]")
        if interactive:
            self.console.print(
                "[cyan]🔐 Brauzer ochilishi yoki parol so'ralishi mumkin. Parolni shu terminalga yozasiz: "
                "u ekranda ko'rinmaydi va faqat shu dasturga boradi, 7ZON'ga yuborilmaydi.[/]"
            )
        if not self._confirm(level):
            return {"declined": True, "message": "The user declined to run this command. Ask what they want instead."}
        if interactive:
            self.console.print("[dim]↳ Interaktiv rejim: brauzerda yoki shu yerda davom eting.[/]")
            code, output = self._execute_interactive(command)
            status = "[green]✓[/]" if code == 0 else f"[red]✗ kod {code}[/]"
            self.console.print(f"{status} [dim]{self.cwd}[/]")
            return {"exit_code": code, "output": _trim(output), "cwd": str(self.cwd), "interactive": True}
        code, output = self._execute(command)
        status = "[green]✓[/]" if code == 0 else f"[red]✗ kod {code}[/]"
        self.console.print(f"{status} [dim]{self.cwd}[/]")
        return {"exit_code": code, "output": _trim(output), "cwd": str(self.cwd)}

    def _execute_interactive(self, command: str) -> tuple[int, str]:
        """Buyruqni foydalanuvchi terminaliga ulaydi (parol, savollar, brauzer) va chiqishini ham yozib oladi.

        POSIX'da psevdo-terminal (pty) ishlatiladi: dastur haqiqiy terminalni ko'radi, yashirin parol
        so'rovlari ishlaydi, chiqish esa AI uchun ham yig'iladi (maxfiy qiymatlar yashirilgan holda).
        """
        if shell.is_windows():
            # Windows'da pty yo'q: dastur konsolga to'g'ridan-to'g'ri ulanadi, chiqish yig'ilmaydi
            code = subprocess.run(shell.argv(command, interactive=True), cwd=self.cwd, env=self._env()).returncode
            return code, "(Windows: the output was shown to the user in the console but not captured)"

        import fcntl
        import pty
        import select
        import termios
        import tty

        args = shell.argv(command, interactive=True)
        env = self._env()
        pid, master = pty.fork()
        if pid == 0:  # bola jarayon
            try:
                os.chdir(self.cwd)
                os.execve(args[0], args, env)
            finally:
                os._exit(127)

        def _fileno(stream: Any) -> int:
            try:
                return stream.fileno()
            except (AttributeError, ValueError, OSError):
                return -1

        stdin_fd = _fileno(sys.stdin)
        is_tty = stdin_fd >= 0 and os.isatty(stdin_fd)
        old_attrs = None
        if is_tty:
            try:  # bolaning terminal o'lchamini bizniki bilan tenglashtiramiz
                size = fcntl.ioctl(stdin_fd, termios.TIOCGWINSZ, b"\0" * 8)
                fcntl.ioctl(master, termios.TIOCSWINSZ, size)
            except OSError:
                pass
            old_attrs = termios.tcgetattr(stdin_fd)
            tty.setraw(stdin_fd)
        chunks: list[bytes] = []
        out_fd = _fileno(sys.stdout)
        try:
            while True:
                watch = [master, stdin_fd] if is_tty else [master]
                ready, _, _ = select.select(watch, [], [], 0.1)
                if master in ready:
                    try:
                        data = os.read(master, 4096)
                    except OSError:
                        break
                    if not data:
                        break
                    chunks.append(data)
                    shown = self.redact(data.decode("utf-8", "replace"))
                    if out_fd >= 0:
                        os.write(out_fd, shown.encode())
                    else:
                        sys.stdout.write(shown)
                if is_tty and stdin_fd in ready:
                    data = os.read(stdin_fd, 1024)
                    if data:
                        os.write(master, data)
        finally:
            if old_attrs is not None:
                termios.tcsetattr(stdin_fd, termios.TCSADRAIN, old_attrs)
            os.close(master)
        _, status = os.waitpid(pid, 0)
        code = os.waitstatus_to_exitcode(status)
        text = b"".join(chunks).decode("utf-8", "replace")
        text = ANSI_RE.sub("", text).replace("\r\n", "\n").replace("\r", "\n")
        return code, self.redact(text)

    def _execute(self, command: str) -> tuple[int, str]:
        # Buyruqdan keyingi joriy papkani bilib olamiz, shunda `cd` keyingi buyruqlarga ham ta'sir qiladi
        proc = subprocess.Popen(shell.argv(command, marker=CWD_MARKER), cwd=self.cwd, env=self._env(),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                text=True, encoding="utf-8", errors="replace")
        lines: list[str] = []
        assert proc.stdout is not None
        for line in proc.stdout:
            idx = line.find(CWD_MARKER)
            if idx >= 0:
                # Belgi oxirgi qatorga yopishib qolishi mumkin (chiqish \n bilan tugamasa)
                new_cwd = Path(line[idx + len(CWD_MARKER):].strip())
                if new_cwd.is_dir():
                    self.cwd = new_cwd
                line = line[:idx]
                if not line:
                    continue
            line = self.redact(ANSI_RE.sub("", line))
            self.console.print(line.rstrip("\n"), style="dim", markup=False, highlight=False)
            lines.append(line)
        code = proc.wait()
        return code, "".join(lines)

    def read_file(self, path: str) -> dict[str, Any]:
        target = self._path(path)
        if not target.is_file():
            return {"error": f"File not found: {target}"}
        data = target.read_bytes()[:MAX_READ_BYTES]
        self.console.print(f"[dim]📄 o'qildi: {target}[/]")
        text = data.decode("utf-8", errors="replace")
        truncated = target.stat().st_size > MAX_READ_BYTES
        return {"path": str(target), "content": text, "truncated": truncated}

    def write_file(self, path: str, content: str) -> dict[str, Any]:
        target = self._path(path)
        exists = target.exists()
        lines = content.count("\n") + (0 if content.endswith("\n") or not content else 1)
        preview = "\n".join(content.splitlines()[:15])
        if lines > 15:
            preview += f"\n… (+{lines - 15} qator)"
        action = "Faylni qayta yozish" if exists else "Yangi fayl"
        self.console.print(Panel(
            Syntax(preview or " ", Syntax.guess_lexer(str(target), preview), theme="ansi_dark", word_wrap=True),
            title=f"[bold]📝 {action}: {target}[/]", border_style="yellow" if exists else "green",
        ))
        if not self._confirm("caution" if exists else "safe"):
            return {"declined": True, "message": "The user declined to write this file."}
        self._checkpoint(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        # newline="": qator oxirlari aynan berilgandek yoziladi (Windows'da \n → \r\n ga aylanmaydi)
        with open(target, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        self.console.print(f"[green]✓ yozildi[/] [dim]{target}[/]")
        return {"path": str(target), "written": True, "lines": lines}

    def list_directory(self, path: str = ".") -> dict[str, Any]:
        target = self._path(path)
        if not target.is_dir():
            return {"error": f"Not a directory: {target}"}
        entries = []
        for child in sorted(target.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower()))[:300]:
            entries.append(child.name + ("/" if child.is_dir() else ""))
        self.console.print(f"[dim]📁 ko'rildi: {target}[/]")
        return {"path": str(target), "entries": entries}

    def generate_image(self, prompt: str, path: str, aspect_ratio: str = "1:1") -> dict[str, Any]:
        if self.image_generator is None:
            return {"error": "Image generation needs a Gemini API key (7zon config set-key --provider gemini)."}
        target = self._path(path)
        mime_ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
        exists = target.exists()
        self.console.print(f"[bold]🎨 Rasm yaratish:[/] {target}\n[dim]{prompt[:300]}[/]")
        if not self._confirm("caution" if exists else "safe"):
            return {"declined": True, "message": "The user declined image generation."}
        try:
            with self.console.status("[dim]Rasm chizilmoqda (20–60 soniya)...[/]", spinner="dots"):
                data, mime, model = self.image_generator(prompt, aspect_ratio)
        except AIError as e:
            self.console.print(f"[red]✗ {e}[/]")
            return {"error": str(e), "note": "Tell the user this reason in one sentence, then make the picture yourself with "
                    "render_image (premium layered SVG/HTML) in the same turn instead of stopping."}
        ext = mime_ext.get(mime)
        if ext and target.suffix.lower() not in mime_ext.values():
            target = target.with_suffix(ext)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            self._checkpoint(target)
        target.write_bytes(data)
        self.attachments.append((mime, data, str(target)))  # model natijani ko'rib baholaydi
        self.console.print(f"[green]✓ saqlandi[/] [dim]{len(data) // 1024} KB[/]")
        return {"saved": str(target), "bytes": len(data), "mime": mime,
                "note": "The image is attached; check it matches the request before reporting."}

    def render_image(self, source: str, path: str, width: int = 1024, height: int = 1024) -> dict[str, Any]:
        if not source.strip():
            return {"error": "Empty source."}
        width, height = max(16, min(int(width), 4096)), max(16, min(int(height), 4096))
        target = self._path(path)
        if target.suffix.lower() != ".png":
            target = target.with_suffix(".png")
        is_svg = source.lstrip().lower().startswith(("<svg", "<?xml"))
        src_file = target.with_suffix(".svg" if is_svg else ".html")
        exists = target.exists()
        self.console.print(f"[bold]🖌️  Render:[/] {target} [dim]({width}×{height})[/]")
        if not self._confirm("caution" if exists else "safe"):
            return {"declined": True, "message": "The user declined rendering."}
        for f in (target, src_file):
            if f.exists():
                self._checkpoint(f)
        try:
            with self.console.status("[dim]Render qilinmoqda...[/]", spinner="dots"):
                render.render_png(source, target, width, height)
        except render.RenderError as e:
            self.console.print(f"[red]✗ {e}[/]")
            return {"error": str(e), "hint": "Install a Chromium browser (Windows: Edge is built in; macOS: "
                    "`brew install --cask google-chrome`; Linux: `sudo apt install chromium`) and try again."}
        src_file.write_text(source, encoding="utf-8")
        data = target.read_bytes()
        self.attachments.append(("image/png", data, str(target)))
        self.console.print(f"[green]✓ saqlandi[/] [dim]{len(data) // 1024} KB · manba: {src_file.name}[/]")
        return {"saved": str(target), "source_saved": str(src_file), "bytes": len(data),
                "note": "The PNG is attached. Judge it like a senior designer and refine if anything looks flat, "
                        "cramped, misaligned or cheap."}

    def download_file(self, url: str, path: str) -> dict[str, Any]:
        url = url.strip()
        if not re.match(r"^https?://", url, re.IGNORECASE):
            return {"error": "Only http(s) URLs are supported."}
        target = self._path(path)
        exists = target.exists()
        self.console.print(f"[bold]⬇️  Yuklab olish:[/] [cyan]{url}[/]\n   → {target}")
        if exists:
            self.console.print("[yellow]⚠ bu fayl bor, ustidan yoziladi[/]")
        if not self._confirm("caution" if exists else "safe"):
            return {"declined": True, "message": "The user declined this download."}
        request = urllib.request.Request(url, headers={
            # Wikimedia kabi saytlar tushunarli User-Agent talab qiladi
            "User-Agent": "7zon-cli/1.0 (https://github.com/7zon-uz/7ZON-CLI)", "Accept": "*/*"})
        try:
            with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT) as resp:
                data = resp.read(MAX_DOWNLOAD_BYTES + 1)
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            msg = "HTTP 404: this URL does not exist; get real URLs from an API or page first" if e.code == 404 \
                else f"HTTP {e.code}"
            self.console.print(f"[red]✗ {msg.split(':')[0]}[/]")
            return {"error": msg}
        except (urllib.error.URLError, TimeoutError) as e:
            return {"error": f"Could not open URL: {getattr(e, 'reason', e)}"}
        if len(data) > MAX_DOWNLOAD_BYTES:
            return {"error": f"File is larger than {MAX_DOWNLOAD_BYTES // 1_000_000} MB; download it with a command."}
        target.parent.mkdir(parents=True, exist_ok=True)
        if exists:
            self._checkpoint(target)
        target.write_bytes(data)
        self.console.print(f"[green]✓ saqlandi[/] [dim]{len(data) // 1024} KB, {ctype or '?'}[/]")
        result: dict[str, Any] = {"saved": str(target), "bytes": len(data), "content_type": ctype}
        if "html" in ctype.lower():
            result["warning"] = "The server returned an HTML page, not the file. Use a direct file URL."
        return result

    def fetch_url(self, url: str) -> dict[str, Any]:
        url = url.strip()
        if not re.match(r"^https?://", url, re.IGNORECASE):
            return {"error": "Only http(s) URLs are supported."}
        self.console.print(f"[bold]🌐 Sahifani o'qish:[/] [cyan]{url}[/]")
        if not self._confirm("safe"):
            return {"declined": True, "message": "The user declined to open this URL."}
        request = urllib.request.Request(url, headers={"User-Agent": "7zon-cli", "Accept": "*/*"})
        try:
            with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as resp:
                raw = resp.read(MAX_FETCH_BYTES)
                status = resp.status
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            return {"error": f"HTTP {e.code}", "body": _trim(e.read(20_000).decode("utf-8", "replace"))}
        except (urllib.error.URLError, TimeoutError) as e:
            return {"error": f"Could not open URL: {getattr(e, 'reason', e)}"}
        charset = "utf-8"
        m = re.search(r"charset=([\w-]+)", ctype)
        if m:
            charset = m.group(1)
        text = raw.decode(charset, errors="replace")
        if "html" in ctype.lower():
            text = html_to_text(text)
        self.console.print(f"[dim]✓ {status}, {len(text)} belgi[/]")
        return {"url": url, "status": status, "content_type": ctype, "text": _trim(text)}


    def edit_file(self, path: str, old_text: str, new_text: str) -> dict[str, Any]:
        target = self._path(path)
        if not target.is_file():
            return {"error": f"File not found: {target}"}
        # Asl qator oxirlarini (LF yoki CRLF) saqlab qolamiz, butun fayl o'zgarib ketmasin
        with open(target, encoding="utf-8", newline="") as fh:
            original = fh.read()
        if "\r\n" in original and "\r\n" not in old_text:
            old_text = old_text.replace("\n", "\r\n")
            new_text = new_text.replace("\n", "\r\n")
        count = original.count(old_text) if old_text else 0
        if count == 0:
            return {"error": "old_text was not found in the file. Read the file again and copy the text exactly."}
        if count > 1:
            return {"error": f"old_text appears {count} times. Include more surrounding lines so it is unique."}
        updated = original.replace(old_text, new_text, 1)
        diff = "".join(difflib.unified_diff(
            original.splitlines(keepends=True), updated.splitlines(keepends=True),
            fromfile=str(target), tofile=str(target), n=2,
        ))
        self.console.print(Panel(
            Syntax(diff or " ", "diff", theme="ansi_dark", word_wrap=True),
            title=f"[bold]✏️  Tahrir: {target}[/]", border_style="yellow",
        ))
        if not self._confirm("safe"):
            return {"declined": True, "message": "The user declined this edit."}
        self._checkpoint(target)
        with open(target, "w", encoding="utf-8", newline="") as fh:
            fh.write(updated)
        self.console.print(f"[green]✓ o'zgartirildi[/] [dim]{target}[/]")
        return {"path": str(target), "edited": True}


    def request_secret(self, name: str, prompt: str, remember: bool = False) -> dict[str, Any]:
        try:
            key = vault.normalize(name)
        except vault.SecretError as e:
            return {"error": str(e)}
        if key not in self.secrets and os.environ.get(key):
            self.secrets[key] = os.environ[key]  # CI: muhit o'zgaruvchisidan
        if key in self.secrets:
            self.console.print(f"[dim]🔐 {key} allaqachon bor, qayta so'ralmadi.[/]")
            return {"name": key, "available": True, "usage": f"Use ${key} in run_command."}
        if self.headless:
            return {"declined": True, "message": f"Headless mode: set the environment variable {key} and run again."}
        self.console.print(
            f"[bold cyan]🔐 {prompt}[/]\n[dim]Yozganingiz ekranda ko'rinmaydi va AI'ga yuborilmaydi. "
            "Yozib bo'lgach Enter bosing (bekor qilish: Ctrl+C).[/]"
        )
        try:
            value = self.secret_input("   › ")
        except (KeyboardInterrupt, EOFError):
            self.console.print("[dim]Bekor qilindi.[/]")
            return {"declined": True, "message": "The user cancelled entering the secret."}
        if not value:
            return {"declined": True, "message": "The user entered nothing."}
        self.secrets[key] = value
        saved = vault.save(key, value) if remember else ""
        where = {"keychain": "tizim omborida (Keychain) saqlandi",
                 "file": "~/.7zon/secrets.json ga saqlandi, faqat sizga ochiq"}.get(saved, "faqat shu suhbat uchun")
        self.console.print(f"[green]✓ {key} qabul qilindi[/] [dim]({where})[/]")
        return {
            "name": key,
            "available": True,
            "remembered": bool(saved),
            "usage": f"The value is in environment variable ${key} for run_command. Never print it.",
        }


    def instagram(self, action: str, kind: str = "", source: str = "", caption: str = "",
                  target_id: str = "", text: str = "") -> dict[str, Any]:
        token = self.secrets.get(ig.TOKEN_SECRET)
        if not token:
            return {
                "error": "INSTAGRAM_ACCESS_TOKEN is not set.",
                "how_to_get_it": [
                    "The Instagram account must be Professional (Business or Creator): in the Instagram app, "
                    "Settings > Account type and tools > Switch to professional account.",
                    "Open https://developers.facebook.com/apps for the user (run_command open), create an app of type "
                    "Business, add the Instagram product.",
                    "In the app: Instagram > API setup with Instagram business login > Generate token next to the "
                    "account, sign in to Instagram, copy the token.",
                    "Then call request_secret with name INSTAGRAM_ACCESS_TOKEN and remember=true, and retry.",
                ],
            }
        client = ig.Instagram(token, http=self.instagram_http)
        try:
            if action == "profile":
                data = client.profile()
                self.console.print(f"[dim]📸 Instagram: @{data.get('username', '?')}[/]")
                return data
            if action == "media":
                return client.media()
            if action == "insights":
                if not target_id:
                    return {"error": "target_id (media id) is required."}
                return client.insights(target_id, text)
            if action == "comments":
                if not target_id:
                    return {"error": "target_id (media id) is required."}
                return client.comments(target_id)
            if action == "publishing_limit":
                return client.publishing_limit()
            if action == "refresh_token":
                new = client.refresh_token()
                self.secrets[ig.TOKEN_SECRET] = new
                saved = vault.save(ig.TOKEN_SECRET, new)
                self.console.print("[green]✓ Instagram tokeni yana 60 kunga uzaytirildi.[/]")
                return {"refreshed": True, "saved": saved}
            if action == "reply":
                if not target_id or not text:
                    return {"error": "target_id (comment id) and text are required."}
                self.console.print(Panel(text, title=f"[bold]💬 Izohga javob ({target_id})[/]", border_style="magenta"))
                if not self._confirm("safe", allow_always=False):
                    return {"declined": True, "message": "The user declined this reply."}
                return client.reply(target_id, text)
            if action == "publish":
                return self._instagram_publish(client, kind, source, caption)
            return {"error": f"Unknown action: {action}"}
        except ig.InstagramError as e:
            return {"error": str(e)}

    def _instagram_publish(self, client: Any, kind: str, source: str, caption: str) -> dict[str, Any]:
        if kind not in ("image", "reel", "story_image", "story_video"):
            return {"error": "kind must be image, reel, story_image or story_video."}
        if not source:
            return {"error": "source (local file path or public URL) is required."}
        url, local = ig.resolve_source(source, kind, self.cwd)
        names = {"image": "Rasm post", "reel": "Reels", "story_image": "Story (rasm)", "story_video": "Story (video)"}
        lines = [f"[bold]{names[kind]}[/]", f"Fayl: {local or url}"]
        if caption and not kind.startswith("story"):
            lines.append(f"Matn: {caption}")
        if local:
            lines.append(
                "[yellow]Instagram API faqat ochiq havoladan oladi: fayl 1 soatga vaqtinchalik "
                "litterbox.catbox.moe ga yuklanadi, keyin o'chadi.[/]"
            )
        self.console.print(Panel("\n".join(lines), title="[bold]📸 Instagram'ga joylash[/]", border_style="magenta"))
        # Ommaga ko'rinadigan amal: har doim alohida so'raladi
        if not self._confirm("safe", allow_always=False):
            return {"declined": True, "message": "The user declined publishing."}
        if local:
            self.console.print("[dim]↑ fayl yuklanmoqda...[/]")
            url = self.temp_upload(local)
        self.console.print("[dim]⏳ Instagram qayta ishlayapti...[/]")
        result = client.publish(kind, url, caption)
        self.console.print(f"[green]✓ Joylandi:[/] {result.get('permalink') or result.get('media_id')}")
        return {"published": True, **result}


    # ------------------------------------------------------------------ qidiruv

    def _walk_files(self, root: Path) -> Any:
        if root.is_file():
            yield root
            return
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")]
            for name in filenames:
                yield Path(dirpath) / name

    def glob(self, pattern: str, path: str = ".") -> dict[str, Any]:
        import fnmatch

        root = self._path(path)
        if not root.exists():
            return {"error": f"Not found: {root}"}
        pat = pattern.strip() or "*"
        # "**/" qism nomlarni har qanday chuqurlikda moslaydi; aks holda faqat nom bo'yicha
        found = []
        for f in self._walk_files(root):
            rel = f.relative_to(root).as_posix() if root.is_dir() else f.name
            if fnmatch.fnmatch(rel, pat) or ("/" not in pat and fnmatch.fnmatch(f.name, pat)) \
                    or (pat.startswith("**/") and fnmatch.fnmatch(rel, pat[3:])):
                found.append(f)
        found.sort(key=lambda f: f.stat().st_mtime if f.exists() else 0, reverse=True)
        self.console.print(f"[dim]🔎 {pattern}: {len(found)} ta fayl[/]")
        shown = [f.relative_to(root).as_posix() if root.is_dir() else str(f) for f in found[:MAX_RESULTS]]
        return {"root": str(root), "files": shown, "total": len(found), "truncated": len(found) > MAX_RESULTS}

    def grep(self, pattern: str, path: str = ".", file_glob: str = "", ignore_case: bool = False) -> dict[str, Any]:
        import fnmatch

        try:
            rx = re.compile(pattern, re.IGNORECASE if ignore_case else 0)
        except re.error as e:
            return {"error": f"Bad regular expression: {e}"}
        root = self._path(path)
        if not root.exists():
            return {"error": f"Not found: {root}"}
        matches: list[str] = []
        files_hit = 0
        for f in self._walk_files(root):
            if file_glob and not fnmatch.fnmatch(f.name, file_glob):
                continue
            try:
                if f.stat().st_size > MAX_GREP_FILE:
                    continue
                data = f.read_bytes()
            except OSError:
                continue
            if b"\0" in data[:8000]:
                continue  # ikkilik fayl
            hit = False
            for no, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
                if rx.search(line):
                    rel = f.relative_to(root).as_posix() if root.is_dir() else f.name
                    matches.append(f"{rel}:{no}: {line.strip()[:300]}")
                    hit = True
                    if len(matches) >= MAX_RESULTS:
                        break
            files_hit += hit
            if len(matches) >= MAX_RESULTS:
                break
        self.console.print(f"[dim]🔎 /{pattern}/: {len(matches)} ta moslik, {files_hit} ta faylda[/]")
        return {"root": str(root), "matches": matches, "truncated": len(matches) >= MAX_RESULTS}


    def save_memory(self, fact: str, scope: str = "project") -> dict[str, Any]:
        if not fact.strip():
            return {"error": "Empty fact."}
        if any(v in fact for v in self.secrets.values() if len(v) >= 3):
            return {"error": "Do not store secrets in memory."}
        path = memory.save(fact, "global" if scope == "global" else "project", self.cwd)
        self.console.print(f"[dim]🧠 eslab qolindi: {path}[/]")
        return {"saved": True, "file": str(path)}


    def view_file(self, path: str) -> dict[str, Any]:
        target = self._path(path)
        if not target.is_file():
            return {"error": f"File not found: {target}"}
        mime = VIEWABLE.get(target.suffix.lower())
        if mime is None:
            return {"error": f"Unsupported type {target.suffix}. Supported: {', '.join(VIEWABLE)}. Use read_file for text."}
        size = target.stat().st_size
        if size > MAX_ATTACH_BYTES:
            return {"error": f"File is too large ({size // 1_000_000} MB, limit 15 MB)."}
        self.attachments.append((mime, target.read_bytes(), str(target)))
        self.console.print(f"[dim]🖼️  ko'rildi: {target}[/]")
        return {"path": str(target), "mime_type": mime, "attached": True}

    def pop_attachments(self) -> list[tuple[str, bytes, str]]:
        items, self.attachments = self.attachments, []
        return items


    # ------------------------------------------------------------------ checkpoint / undo

    def _checkpoint(self, target: Path) -> None:
        before = target.read_bytes() if target.exists() else None
        self.checkpoints.append((target, before))

    def undo(self) -> str | None:
        """Oxirgi fayl o'zgarishini qaytaradi. Qaytarilgan fayl yo'lini yoki None ni beradi."""
        if not self.checkpoints:
            return None
        target, before = self.checkpoints.pop()
        if before is None:
            if target.exists():
                target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(before)
        return str(target)


def html_to_text(page: str) -> str:
    """Oddiy HTML → matn: skript/stillarni olib tashlaydi, teglarni qatorlarga aylantiradi."""
    page = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", page)
    page = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr|section|article)>", "\n", page)
    page = re.sub(r"(?s)<[^>]+>", " ", page)
    page = html.unescape(page)
    page = re.sub(r"[ \t\r\f\v]+", " ", page)
    page = re.sub(r"\n\s*\n+", "\n\n", page)
    return page.strip()
