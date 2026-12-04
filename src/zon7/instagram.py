"""Instagram rasmiy API (Instagram API with Instagram Login) bilan ishlash.

Talablar: Instagram Professional (Business yoki Creator) akkaunt va Meta dasturchilar panelidan
olingan access token ("Instagram > API setup with Instagram business login > Generate token").
Token 60 kun amal qiladi va refresh_access_token bilan uzaytiriladi.
"""

from __future__ import annotations

import json
import mimetypes
import os
import platform
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

API_VERSION = "v27.0"
GRAPH = f"https://graph.instagram.com/{API_VERSION}"
TOKEN_SECRET = "INSTAGRAM_ACCESS_TOKEN"
# Kompyuterdagi faylni API'ga berish uchun vaqtinchalik ochiq havola kerak (1 soatdan keyin o'chadi)
TEMP_HOST = "https://litterbox.catbox.moe/resources/internals/api.php"
TIMEOUT = 60

PROFILE_FIELDS = "user_id,username,name,account_type,followers_count,follows_count,media_count"
MEDIA_FIELDS = "id,caption,media_type,timestamp,permalink,like_count,comments_count"
DEFAULT_METRICS = "views,reach,likes,comments,saved,shares,total_interactions"


class InstagramError(Exception):
    pass


Http = Callable[[str, str, dict[str, str] | None, bytes | None, dict[str, str] | None], dict[str, Any]]


def default_http(method: str, url: str, params: dict[str, str] | None = None,
                 body: bytes | None = None, headers: dict[str, str] | None = None) -> dict[str, Any]:
    if params:
        encoded = urllib.parse.urlencode(params)
        if method == "GET":
            url = f"{url}?{encoded}"
        elif body is None:
            body = encoded.encode()
            headers = {**(headers or {}), "Content-Type": "application/x-www-form-urlencoded"}
    req = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": "7zon-cli", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(raw).get("error", {})
            raise InstagramError(f"Instagram API xatosi ({e.code}): {err.get('message', raw[:300])}") from None
        except json.JSONDecodeError:
            raise InstagramError(f"HTTP {e.code}: {raw[:300]}") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise InstagramError(f"Ulanib bo'lmadi: {getattr(e, 'reason', e)}") from None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"text": raw.strip()}


class Instagram:
    def __init__(self, token: str, http: Http = default_http) -> None:
        self.token = token
        self.http = http
        self._user_id: str | None = None

    def _get(self, path: str, **params: str) -> dict[str, Any]:
        return self.http("GET", f"{GRAPH}/{path}", {**params, "access_token": self.token}, None, None)

    def _post(self, path: str, **params: str) -> dict[str, Any]:
        return self.http("POST", f"{GRAPH}/{path}", {**params, "access_token": self.token}, None, None)

    # ------------------------------------------------------------------ o'qish

    def profile(self) -> dict[str, Any]:
        data = self._get("me", fields=PROFILE_FIELDS)
        self._user_id = str(data.get("user_id") or data.get("id") or "")
        return data

    def user_id(self) -> str:
        if not self._user_id:
            self.profile()
        if not self._user_id:
            raise InstagramError("Akkaunt ID sini olib bo'lmadi.")
        return self._user_id

    def media(self, limit: int = 10) -> dict[str, Any]:
        return self._get(f"{self.user_id()}/media", fields=MEDIA_FIELDS, limit=str(limit))

    def insights(self, media_id: str, metrics: str = "") -> dict[str, Any]:
        return self._get(f"{media_id}/insights", metric=metrics or DEFAULT_METRICS)

    def comments(self, media_id: str) -> dict[str, Any]:
        return self._get(f"{media_id}/comments", fields="id,text,username,timestamp")

    def publishing_limit(self) -> dict[str, Any]:
        return self._get(f"{self.user_id()}/content_publishing_limit", fields="quota_usage,config")

    # ------------------------------------------------------------------ yozish

    def reply(self, comment_id: str, message: str) -> dict[str, Any]:
        return self._post(f"{comment_id}/replies", message=message)

    def publish(self, kind: str, media_url: str, caption: str = "",
                wait: Callable[[float], None] = time.sleep, max_wait: int = 300) -> dict[str, Any]:
        """kind: image | reel | story_image | story_video."""
        params: dict[str, str] = {}
        if kind == "image":
            params["image_url"] = media_url
        elif kind == "reel":
            params.update(media_type="REELS", video_url=media_url)
        elif kind == "story_image":
            params.update(media_type="STORIES", image_url=media_url)
        elif kind == "story_video":
            params.update(media_type="STORIES", video_url=media_url)
        else:
            raise InstagramError(f"Noma'lum turi: {kind}")
        if caption and not kind.startswith("story"):
            params["caption"] = caption
        container = self._post(f"{self.user_id()}/media", **params)
        cid = container.get("id")
        if not cid:
            raise InstagramError(f"Konteyner yaratilmadi: {container}")
        # Video qayta ishlanguncha kutamiz (hujjat: 5 daqiqagacha)
        waited = 0
        while True:
            status = self._get(cid, fields="status_code").get("status_code", "FINISHED")
            if status == "FINISHED":
                break
            if status in ("ERROR", "EXPIRED"):
                raise InstagramError(f"Media qayta ishlanmadi: {status}")
            if waited >= max_wait:
                raise InstagramError("Media 5 daqiqada tayyor bo'lmadi.")
            wait(5)
            waited += 5
        published = self._post(f"{self.user_id()}/media_publish", creation_id=cid)
        media_id = published.get("id")
        if not media_id:
            raise InstagramError(f"Joylab bo'lmadi: {published}")
        link = self._get(media_id, fields="permalink").get("permalink", "")
        return {"media_id": media_id, "permalink": link}

    def refresh_token(self) -> str:
        data = self.http("GET", "https://graph.instagram.com/refresh_access_token",
                         {"grant_type": "ig_refresh_token", "access_token": self.token}, None, None)
        new = data.get("access_token")
        if not new:
            raise InstagramError(f"Token yangilanmadi: {data}")
        self.token = new
        return new


# ---------------------------------------------------------------------- fayllar

def ensure_jpeg(path: Path) -> Path:
    """Instagram rasmlar uchun faqat JPEG qabul qiladi. Kerak bo'lsa macOS sips bilan aylantiradi."""
    if path.suffix.lower() in (".jpg", ".jpeg"):
        return path
    out = Path(tempfile.mkdtemp(prefix="7zon-ig-")) / (path.stem + ".jpg")
    if platform.system() == "Darwin":
        proc = subprocess.run(["sips", "-s", "format", "jpeg", str(path), "--out", str(out)],
                              capture_output=True, text=True)
        if proc.returncode == 0 and out.exists():
            return out
    try:
        from PIL import Image  # ixtiyoriy

        Image.open(path).convert("RGB").save(out, "JPEG", quality=92)
        return out
    except Exception:
        raise InstagramError("Rasm JPEG formatida bo'lishi kerak (.jpg). Aylantirib bo'lmadi.") from None


def upload_temp(path: Path, http_post: Callable[[str, bytes, str], str] | None = None) -> str:
    """Faylni 1 soatlik vaqtinchalik ochiq havolaga yuklaydi va URL qaytaradi."""
    boundary = uuid.uuid4().hex
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"reqtype\"\r\n\r\nfileupload\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"time\"\r\n\r\n1h\r\n".encode(),
        (f"--{boundary}\r\nContent-Disposition: form-data; name=\"fileToUpload\"; filename=\"{path.name}\"\r\n"
         f"Content-Type: {ctype}\r\n\r\n").encode() + path.read_bytes() + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)
    content_type = f"multipart/form-data; boundary={boundary}"
    if http_post is None:
        req = urllib.request.Request(TEMP_HOST, data=body, method="POST",
                                     headers={"Content-Type": content_type, "User-Agent": "7zon-cli"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                url = resp.read().decode().strip()
        except (urllib.error.URLError, TimeoutError) as e:
            raise InstagramError(f"Faylni vaqtinchalik yuklab bo'lmadi: {getattr(e, 'reason', e)}") from None
    else:
        url = http_post(TEMP_HOST, body, content_type).strip()
    if not url.startswith("https://"):
        raise InstagramError(f"Vaqtinchalik havola olinmadi: {url[:200]}")
    return url


def resolve_source(source: str, kind: str, cwd: Path) -> tuple[str, Path | None]:
    """URL bo'lsa o'zi, aks holda mahalliy fayl yo'li (keyin vaqtinchalik yuklanadi)."""
    source = source.strip()
    if source.startswith(("http://", "https://")):
        return source, None
    path = Path(os.path.expanduser(source))
    path = (path if path.is_absolute() else cwd / path).resolve()
    if not path.is_file():
        raise InstagramError(f"Fayl topilmadi: {path}")
    if kind in ("image", "story_image"):
        path = ensure_jpeg(path)
    return "", path
