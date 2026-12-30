"""initData tekshiruvi va audioni chatga yuborish."""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
import yt_dlp
from dotenv import load_dotenv
from fastapi import Header, HTTPException

import db
from youtube_api import is_youtube_id
from ytdl import UNAVAILABLE, is_permanent, ydl

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "")
MAX_BYTES = 49 * 1024 * 1024   # Bot API yuklash chegarasi 50 MB
slots = asyncio.Semaphore(1)   # bitta yt-dlp joyi striming uchun bo'sh qoladi
busy: set = set()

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
        "max_filesize": MAX_BYTES,
        "format": "bestaudio[format_id!*=preview][acodec^=mp4a]/bestaudio[format_id!*=preview][ext=mp3]",
        "outtmpl": f"{folder}/{video_id}.%(ext)s",
        "match_filter": yt_dlp.utils.match_filter_func("duration <= 1200"),
    }
    with ydl(**opts) as y:
        y.download([f"https://api.soundcloud.com/tracks/{video_id}"])
    files = list(Path(folder).glob(f"{video_id}.*"))
    path = files[0] if files else Path(folder) / f"{video_id}.m4a"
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


async def send_link(user_id: int, text: str):
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            await client.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                              data={"chat_id": user_id, "text": text,
                                    "link_preview_options": '{"is_disabled": true}'})
    except httpx.HTTPError:
        logging.warning("Xabar yuborilmadi")   # tokenni logga yozmaymiz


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
        if is_youtube_id(video_id):          # YouTube'dan yuklamaymiz, havola yuboramiz
            await send_link(user_id, f"🔗 {title}\nhttps://youtu.be/{video_id}")
            return
        if video_id in db.blocked_ids():
            raise HTTPException(422, UNAVAILABLE)
        async with slots:
            # papka blokdan chiqishda fayl bilan birga o'chadi
            with tempfile.TemporaryDirectory() as folder:
                try:
                    path = await asyncio.to_thread(download, video_id, folder)
                except HTTPException:
                    raise
                except Exception as e:
                    if is_permanent(e):
                        db.block(video_id)
                        raise HTTPException(422, UNAVAILABLE)
                    logging.exception("Yuklash xatosi: %s", video_id)
                    raise HTTPException(502, "Audioni yuklab bo'lmadi")
                with path.open("rb") as f:
                    answer = await send_audio(data, {"audio": (path.name, f, "audio/mpeg" if path.suffix == ".mp3" else "audio/mp4")})
        if not answer.get("ok"):
            raise HTTPException(502, "Telegram audioni qabul qilmadi")
        db.set_file_id(video_id, answer["result"].get("audio", {}).get("file_id"))
    finally:
        busy.discard(user_id)


async def deliver_quietly(user_id: int, video_id: str, title: str, channel: str):
    """Fonda yuboradi; xato bo'lsa foydalanuvchiga chatda xabar beradi."""
    try:
        await deliver(user_id, video_id, title, channel)
    except HTTPException as e:
        logging.warning("Yuborilmadi %s: %s", video_id, e.detail)   # tracebacksiz
        text = e.detail
        await send_link(user_id, text)
    except Exception:
        logging.exception("Yuborilmadi: %s", video_id)
        text = "Qo'shiqni yuborib bo'lmadi"
        await send_link(user_id, text)


def mac(msg: str) -> str:
    return hmac.new(TOKEN.encode(), msg.encode(), hashlib.sha256).hexdigest()


BOT_KEY = mac("bot")


def search_access(x_init_data: str = Header(""), x_bot_key: str = Header("")):
    if not hmac.compare_digest(x_bot_key.encode(), BOT_KEY.encode()):
        current_user(x_init_data)


def signed(track: dict) -> dict:
    """6 soat amal qiladigan imzolangan striming havolasi."""
    vid, exp = track["id"], int(time.time()) + 6 * 3600
    return {**track, "stream_url": f"/stream/{vid}?exp={exp}&sig={mac(f'{vid}:{exp}')}"}
