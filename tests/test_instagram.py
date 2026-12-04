import io

import pytest
from rich.console import Console

from zon7 import instagram as ig
from zon7.tools import ToolRunner

TOKEN = "IGAAtesttoken123456"


class FakeGraph:
    """graph.instagram.com o'rniga: so'rovlarni yozib boradi va tayyor javob qaytaradi."""

    def __init__(self, statuses=("FINISHED",)):
        self.calls = []
        self.statuses = list(statuses)

    def __call__(self, method, url, params=None, body=None, headers=None):
        self.calls.append((method, url.replace(ig.GRAPH, ""), dict(params or {})))
        path = url.replace(ig.GRAPH, "")
        if path == "/me":
            return {"user_id": "1784", "username": "sevenzon", "followers_count": 120, "media_count": 3}
        if path == "/1784/media" and method == "POST":
            return {"id": "C1"}
        if path == "/C1":
            return {"status_code": self.statuses.pop(0) if self.statuses else "FINISHED"}
        if path == "/1784/media_publish":
            return {"id": "M1"}
        if path == "/M1":
            return {"permalink": "https://www.instagram.com/p/abc/"}
        if path.endswith("/replies"):
            return {"id": "R1"}
        if "refresh_access_token" in url:
            return {"access_token": "IGAAnewtoken987654", "expires_in": 5184000}
        return {"data": []}


def runner(tmp_path, answers, token=True):
    answers = list(answers)
    r = ToolRunner(Console(file=io.StringIO(), width=100), lambda p: answers.pop(0), cwd=tmp_path,
                   secret_input=lambda p: answers.pop(0), load_saved_secrets=False)
    if token:
        r.secrets[ig.TOKEN_SECRET] = TOKEN
    r.instagram_http = FakeGraph()
    return r


def call(r, **kw):
    args = {"action": "", "kind": "", "source": "", "caption": "", "target_id": "", "text": ""}
    args.update(kw)
    return r("instagram", args)


def test_missing_token_explains_setup(tmp_path):
    res = call(runner(tmp_path, [], token=False), action="profile")
    assert "INSTAGRAM_ACCESS_TOKEN" in res["error"]
    assert any("Generate token" in step for step in res["how_to_get_it"])


def test_profile_and_token_never_returned(tmp_path):
    r = runner(tmp_path, [])
    res = call(r, action="profile")
    assert res["username"] == "sevenzon"
    assert r.instagram_http.calls[0][2]["access_token"] == TOKEN  # token API'ga boradi
    assert TOKEN not in str(res)


def test_publish_image_from_url(tmp_path):
    r = runner(tmp_path, ["y"])
    res = call(r, action="publish", kind="image", source="https://example.com/a.jpg", caption="Salom!")
    assert res["published"] and res["permalink"].endswith("/p/abc/")
    create = [c for c in r.instagram_http.calls if c[1] == "/1784/media"][0]
    assert create[2]["image_url"] == "https://example.com/a.jpg" and create[2]["caption"] == "Salom!"


def test_publish_local_file_uses_temp_upload(tmp_path):
    (tmp_path / "rasm.jpg").write_bytes(b"\xff\xd8fakejpeg")
    r = runner(tmp_path, ["y"])
    uploaded = []
    r.temp_upload = lambda path: uploaded.append(path.name) or "https://litter.catbox.moe/x.jpg"
    res = call(r, action="publish", kind="image", source="rasm.jpg", caption="")
    assert uploaded == ["rasm.jpg"] and res["published"]
    assert "litterbox.catbox.moe" in r.console.file.getvalue()  # foydalanuvchiga aytilgan


def test_story_and_reel_params(tmp_path):
    r = runner(tmp_path, ["y", "y"])
    call(r, action="publish", kind="story_image", source="https://x/s.jpg", caption="ignored")
    call(r, action="publish", kind="reel", source="https://x/v.mp4", caption="Reels")
    creates = [c[2] for c in r.instagram_http.calls if c[1] == "/1784/media"]
    assert creates[0]["media_type"] == "STORIES" and "caption" not in creates[0]
    assert creates[1]["media_type"] == "REELS" and creates[1]["video_url"] == "https://x/v.mp4"


def test_publish_declined_does_nothing(tmp_path):
    r = runner(tmp_path, ["n"])
    assert call(r, action="publish", kind="image", source="https://x/a.jpg").get("declined")
    assert not any(c[1] == "/1784/media_publish" for c in r.instagram_http.calls)


def test_publish_asks_even_with_auto_approve(tmp_path):
    r = runner(tmp_path, ["n"])
    r.auto_approve = True
    assert call(r, action="publish", kind="image", source="https://x/a.jpg").get("declined")


def test_video_waits_for_processing():
    fake = FakeGraph(statuses=["IN_PROGRESS", "IN_PROGRESS", "FINISHED"])
    waits = []
    client = ig.Instagram(TOKEN, http=fake)
    res = client.publish("reel", "https://x/v.mp4", "", wait=waits.append)
    assert res["media_id"] == "M1" and waits == [5, 5]


def test_video_error_status():
    client = ig.Instagram(TOKEN, http=FakeGraph(statuses=["ERROR"]))
    with pytest.raises(ig.InstagramError):
        client.publish("reel", "https://x/v.mp4", "", wait=lambda s: None)


def test_reply_and_refresh(tmp_path, monkeypatch):
    from zon7 import secrets as vault

    monkeypatch.setattr(vault, "save", lambda k, v: True)
    r = runner(tmp_path, ["y"])
    assert call(r, action="reply", target_id="C9", text="Rahmat!")["id"] == "R1"
    res = call(r, action="refresh_token")
    assert res["refreshed"] and r.secrets[ig.TOKEN_SECRET] == "IGAAnewtoken987654"
    assert "IGAAnewtoken987654" not in str(res)


def test_missing_local_file(tmp_path):
    res = call(runner(tmp_path, []), action="publish", kind="image", source="yoq.jpg")
    assert "topilmadi" in res["error"]
