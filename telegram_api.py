"""initData tekshiruvi va audioni chatga yuborish."""
import asyncio
import hashlib
import hmac
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
import yt_dlp
from dotenv import load_dotenv
from fastapi import Header, HTTPException

import db

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "")
MAX_BYTES = 49 * 1024 * 1024   # Bot API yuklash chegarasi 50 MB
slots = asyncio.Semaphore(2)   # bir vaqtda ko'pi bilan 2 ta yuklash
busy: set = set()

# Render Secret File (/etc/secrets/cookies.txt) read-only bo'lgani uchun
# uni yozish mumkin bo'lgan /tmp/cookies.txt ga nusxalaymiz
COOKIE_FILE = None
if os.path.exists("/etc/secrets/cookies.txt"):
    shutil.copy("/etc/secrets/cookies.txt", "/tmp/cookies.txt")
    COOKIE_FILE = "/tmp/cookies.txt"
elif os.path.exists("cookies.txt"):
    COOKIE_FILE = "cookies.txt"


def current_user(x_init_data: str = Header("")) -> int:
    """Telegram imzosini tekshiradi: boshqa odamning user_id sini yozib bo'lmaydi."""
    data = dict(parse_qsl(x_init_data))
    given = data.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    real = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    try:
        if not TOKEN or not hmac.compare_digest(real.encode(), given.encode()):
            raise ValueError
        if time.time() - int(data["auth_date"]) > 86400:
            raise ValueError
        return int(json.loads(data["user"])["id"])
    except (ValueError, KeyError):
        raise HTTPException(401, "Mini App'ni Telegram ichida qayta oching")


def download(video_id: str, folder: str) -> Path:
    opts = {
        "quiet": True, "noplaylist": True, "max_filesize": MAX_BYTES,
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": f"{folder}/{video_id}.%(ext)s",
        "match_filter": yt_dlp.utils.match_filter_func("duration <= 1200"),
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}],
    }
    if COOKIE_FILE:
        opts["cookiefile"] = COOKIE_FILE
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([f"https://www.youtube.com/watch?v={video_id}"])
    path = Path(folder) / f"{video_id}.m4a"
    if not path.exists() or path.stat().st_size > MAX_BYTES:
        raise HTTPException(413, "Qo'shiq juda uzun yoki katta")
    return path


async def send_audio(data: dict, files=None) -> dict:
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            r = await client.post(f"https://api.telegram.org/bot{TOKEN}/sendAudio",
                                  data=data, files=files)
            answer = r.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Telegram bilan aloqa bo'lmadi")   # tokenni logga yozmaymiz
    if answer.get("error_code") == 403:
        raise HTTPException(403, "Avval botga /start yuboring")
    return answer


async def deliver(user_id: int, video_id: str, title: str, channel: str):
    if user_id in busy:
        raise HTTPException(429, "Oldingi qo'shiq hali yuborilmoqda")
    busy.add(user_id)
    try:
        data = {"chat_id": user_id, "title": title, "performer": channel}
        file_id = db.get_file_id(video_id)
        if file_id:
            if (await send_audio({**data, "audio": file_id})).get("ok"):
                return
            db.set_file_id(video_id, None)   # eskirgan file_id
        async with slots:
            # papka blokdan chiqishda fayl bilan birga o'chadi
            with tempfile.TemporaryDirectory() as folder:
                try:
                    path = await asyncio.to_thread(download, video_id, folder)
                except HTTPException:
                    raise
                except Exception:
                    raise HTTPException(502, "Audioni yuklab bo'lmadi")
                with path.open("rb") as f:
                    answer = await send_audio(data, {"audio": (path.name, f, "audio/mp4")})
        if not answer.get("ok"):
            raise HTTPException(502, "Telegram audioni qabul qilmadi")
        db.set_file_id(video_id, answer["result"].get("audio", {}).get("file_id"))
    finally:
        busy.discard(user_id)
