from pathlib import Path

import pytest

from zon7 import render

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="#fc0"/></svg>'


def test_wrap_svg_sets_exact_size():
    page = render.wrap(SVG, 640, 320)
    assert page.startswith("<!DOCTYPE html>")
    assert "width:640px;height:320px" in page and SVG in page


def test_wrap_keeps_full_html():
    html = "<!DOCTYPE html><html><body>hi</body></html>"
    assert render.wrap(html, 10, 10) == html


def test_render_png_uses_headless_browser(tmp_path):
    seen = {}

    class FakeProc:
        def __init__(self, args, **kw):
            seen["args"] = args
            shot = next(a for a in args if a.startswith("--screenshot=")).split("=", 1)[1]
            Path(shot).write_bytes(b"\x89PNG")
            self.killed = False

        def poll(self):  # Windows'dagidek: fayl tayyor, lekin jarayon hali ochiq
            return None

        def kill(self):
            seen["killed"] = True

        def wait(self, timeout=None):
            return 0

    out = render.render_png(SVG, tmp_path / "a" / "logo.png", 512, 256, browser="chrome", popen=FakeProc)
    assert seen["killed"]
    assert out.read_bytes() == b"\x89PNG"
    assert "--headless=new" in seen["args"] and "--window-size=512,256" in seen["args"]


def test_render_png_without_browser(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "find_browser", lambda: None)
    with pytest.raises(render.RenderError):
        render.render_png(SVG, tmp_path / "x.png", 10, 10)


@pytest.mark.skipif(render.find_browser() is None, reason="Chromium brauzer yo'q")
def test_render_png_real_browser(tmp_path):
    out = render.render_png(SVG, tmp_path / "real.png", 64, 32)
    data = out.read_bytes()
    assert data[:4] == b"\x89PNG"
    assert int.from_bytes(data[16:20], "big") == 64 and int.from_bytes(data[20:24], "big") == 32


def test_render_tool_saves_png_and_source(tmp_path, monkeypatch):
    import io

    from rich.console import Console

    from zon7.tools import ToolRunner

    def fake_render(source, out, w, h):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"\x89PNG")
        return out

    monkeypatch.setattr(render, "render_png", fake_render)
    r = ToolRunner(Console(file=io.StringIO()), lambda p: "y", cwd=tmp_path, load_saved_secrets=False)
    out = r("render_image", {"source": SVG, "path": "app/logo", "width": 1024, "height": 1024})
    assert Path(out["saved"]).name == "logo.png"
    assert (tmp_path / "app" / "logo.svg").read_text() == SVG
    assert r.pop_attachments()[0][0] == "image/png"


def test_render_png_retries_after_a_hang(tmp_path):
    calls = []

    class Proc:
        def __init__(self, args, **kw):
            calls.append(args)
            if len(calls) == 2:  # birinchisi osilib qoldi, ikkinchisi rasmni yozadi
                shot = next(a for a in args if a.startswith("--screenshot=")).split("=", 1)[1]
                Path(shot).write_bytes(b"\x89PNG")

        def poll(self):
            return None

        def kill(self):
            pass

        def wait(self, timeout=None):
            return 0

    out = render.render_png(SVG, tmp_path / "r.png", 10, 10, browser="edge", popen=Proc, timeout=2)
    assert out.read_bytes() == b"\x89PNG" and len(calls) == 2
    assert calls[0] != calls[1]  # har urinishga yangi profil
