"""FastAPI backend: qidiruv va diskka yozmasdan striming."""
import asyncio
import hmac
import logging
import re
import time
from pathlib import Path
from urllib.parse import quote, urljoin

import httpx
import yt_dlp
from dotenv import load_dotenv

load_dotenv()   # db va boshqa modullar .env ni o'qishidan oldin
from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

import db
import youtube_api
from search_utils import fuzzy_search, normalize_text
from telegram_api import current_user, deliver_quietly, mac, search_access, signed
from youtube_api import is_youtube_id
from ytdl import UNAVAILABLE, is_permanent, ydl

TTL = 3600            # kesh muddati: 1 soat
MAX_ITEMS = 1000      # kesh cheksiz o'smasligi uchun
CHUNK = 512 * 1024    # Bir martada olinadigan bo'lak
INDEX = Path(__file__).parent / "static" / "index.html"
log = logging.getLogger("music")

search_cache: dict = {}   # so'rov -> (muddat, natijalar)
stream_cache: dict = {}   # video_id -> (muddat, ma'lumot)
library: dict = {}        # video_id -> trek (fuzzy qidiruv uchun)


def cache_get(cache, key):
    item = cache.get(key)
    if item and item[0] > time.time():
        return item[1]
    cache.pop(key, None)
    return None


def cache_set(cache, key, value):
    if len(cache) >= MAX_ITEMS:
        cache.pop(next(iter(cache)))
    cache[key] = (time.time() + TTL, value)


# keraksiz natijalar (so'rovda o'zi yozilgan bo'lsa, filtrlanmaydi)
JUNK = re.compile(r"\b(cocomelon|nursery|for kids|kids songs?|bolalar|detsk\w*|multik\w*|"
                  r"reaction|trailer|tutorial|gameplay|podcast|shorts)\b")


def clean_results(query: str, tracks: list) -> list:
    wanted = JUNK.search(normalize_text(query))
    good = [t for t in tracks if 60 <= t["duration"] <= 900
            and (wanted or not JUNK.search(normalize_text(f"{t['title']} {t['channel']}")))]
    # rasmiy manbalar yuqorida
    good.sort(key=lambda t: not (t["channel"].endswith("- Topic")
                                 or "official" in f"{t['title']} {t['channel']}".lower()))
    return good


def sc_search(query: str) -> list:
    """SoundCloud: server orqali striming qilinadigan treklar."""
    opts = {"quiet": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"scsearch25:{query}", download=False)
    tracks = []
    for e in info.get("entries") or []:
        vid, duration = e.get("id"), e.get("duration")
        if not vid or not duration:
            continue
        vid = str(vid)
        thumb = e.get("thumbnail") or ""
        if not thumb and e.get("thumbnails"):
            thumb = e["thumbnails"][-1].get("url") or ""
        tracks.append({
            "id": vid,
            "title": e.get("title") or "Nomsiz",
            "channel": e.get("uploader") or e.get("channel") or "",
            "duration": int(duration),
            "thumbnail": thumb,
        })
    return clean_results(query, tracks)[:15]


# so'rovda bo'lmasa, bunday nusxalar "mos natija" hisoblanmaydi
VARIANT = re.compile(r"\b(cover|remix|karaoke|instrumental|nightcore|slowed|sped|reverb|8d|mashup)\b")


def is_match(query: str, track: dict) -> bool:
    """So'rovning barcha so'zlari bor va bu cover/remix emas."""
    q = normalize_text(query)
    title = normalize_text(f"{track['title']} {track['channel']}")
    squeezed = title.replace(" ", "")          # 'redred' ~ 'RED RED'
    if VARIANT.search(title) and not VARIANT.search(q):
        return False
    return bool(q) and all(w in squeezed for w in q.split())


async def find_tracks(query: str, with_youtube: bool = False) -> list:
    """Avval SoundCloud (audio). Mos trek bo'lmasa yoki so'ralsa, YouTube."""
    try:
        sc = await asyncio.to_thread(sc_search, query)
        error = None
    except Exception as e:
        log.warning("SoundCloud qidiruvi: %r", e)
        sc, error = [], e
    blocked = db.blocked_ids()
    sc = [t for t in sc if t["id"] not in blocked]
    good = [t for t in sc if is_match(query, t)]
    if good and not with_youtube:
        return good[:12]        # YouTube kvotasi sarflanmaydi
    try:
        yt = clean_results(query, await youtube_api.search(http, query))[:8]
    except Exception as e:
        log.warning("YouTube qidiruvi: %r", e)
        yt = []
    if error and not yt:
        raise error
    rest = [t for t in sc if t not in good]
    return good[:8] + yt + rest[:5]


def sc_resolve(video_id: str) -> dict:
    """SoundCloud ID dan audio URL. DRM formatlar ishlatilmaydi."""
    opts = {"skip_download": True,
            "format": "bestaudio[format_id!*=preview][acodec^=mp4a]/bestaudio[format_id!*=preview][ext=mp3]"}
    with ydl(**opts) as y:
        info = y.extract_info(f"https://api.soundcloud.com/tracks/{video_id}", download=False)
    mime = {"m4a": "audio/mp4", "mp4": "audio/mp4", "mp3": "audio/mpeg"}
    return {"url": info["url"], "headers": dict(info.get("http_headers") or {}),
            "mime": mime.get(info.get("ext"), "audio/mpeg"),
            "hls": str(info.get("protocol", "")).startswith("m3u8")}


db.init()
http = httpx.AsyncClient(timeout=30, follow_redirects=True)
router = APIRouter()


@router.get("/")
@router.get("/miniapp")
@router.get("/miniapp/")
async def index():
    return FileResponse(INDEX)


@router.get("/search", dependencies=[Depends(search_access)])
async def search(q: str = Query(..., min_length=1, max_length=100), yt: bool = False):
    key = normalize_text(q)
    if not key:
        return {"results": []}
    cache_key = (key, yt)
    results = cache_get(search_cache, cache_key)
    if results is None:
        try:
            results = await find_tracks(q.strip(), yt)
        except Exception:
            log.exception("Qidiruv xatosi")
            results = []
            if not fuzzy_search(q, library):
                raise HTTPException(502, "Musiqa qidiruvi ishlamadi")
        # YouTube so'ralgan, lekin kelmagan bo'lsa keshlamaymiz
        if results and (not yt or any(is_youtube_id(t["id"]) for t in results)):
            cache_set(search_cache, cache_key, results)
            for t in results:
                library[t["id"]] = t
            while len(library) > MAX_ITEMS:
                library.pop(next(iter(library)))
    ids = {t["id"] for t in results}
    extra = [t for t in fuzzy_search(q, library) if t["id"] not in ids]
    blocked = db.blocked_ids()
    return {"results": [signed(t) for t in results + extra if t["id"] not in blocked]}


class Song(BaseModel):
    user_id: int
    video_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    title: str = Field(max_length=300)
    channel: str = Field("", max_length=200)


class Favorite(Song):
    duration: int = 0
    thumbnail: str = Field("", max_length=500)


def same_user(user_id: int, real: int):
    if user_id != real:
        raise HTTPException(403, "Ruxsat yo'q")


@router.get("/favorites/{user_id}")
def get_favorites(user_id: int, real: int = Depends(current_user)):
    same_user(user_id, real)
    return {"results": [signed(t) for t in db.list_favorites(user_id)]}


@router.post("/favorites")
def add_favorite(song: Favorite, real: int = Depends(current_user)):
    same_user(song.user_id, real)
    db.add_favorite(real, song.video_id, song.title, song.channel, song.duration,
                    f"https://i.ytimg.com/vi/{song.video_id}/mqdefault.jpg"
                    if is_youtube_id(song.video_id) else
                    song.thumbnail if song.thumbnail.startswith("https://") else "")
    return {"ok": True}


@router.delete("/favorites/{user_id}/{video_id}")
def remove_favorite(user_id: int, video_id: str, real: int = Depends(current_user)):
    same_user(user_id, real)
    db.delete_favorite(user_id, video_id)
    return {"ok": True}


@router.post("/send-to-chat", status_code=202)
async def send_to_chat(song: Song, tasks: BackgroundTasks, real: int = Depends(current_user)):
    same_user(song.user_id, real)
    if not db.get_file_id(song.video_id):
        check_blocked(song.video_id)
    tasks.add_task(deliver_quietly, real, song.video_id, song.title, song.channel)
    return {"ok": True}


inflight: dict = {}


def check_blocked(video_id: str):
    if video_id in db.blocked_ids():
        raise HTTPException(422, UNAVAILABLE)


async def resolve(video_id: str) -> dict:
    """Bir qo'shiqqa parallel so'rovlar bitta extraction'ni kutadi."""
    check_blocked(video_id)
    if info := cache_get(stream_cache, video_id):
        return info
    task = inflight.get(video_id)
    if not task:
        task = inflight[video_id] = asyncio.create_task(asyncio.to_thread(sc_resolve, video_id))
        task.add_done_callback(lambda _: inflight.pop(video_id, None))
    try:
        info = await asyncio.shield(task)
    except Exception as e:
        if not is_permanent(e):
            raise
        db.block(video_id)
        log.warning("Trek mavjud emas (DRM/preview): %s", video_id)
        raise HTTPException(422, UNAVAILABLE)
    cache_set(stream_cache, video_id, info)
    return info


async def fetch_chunk(video_id: str, start: int, end: int):
    """[start, end] bo'lagini oladi. Havola eskirgan bo'lsa bir marta yangilaydi."""
    for attempt in range(2):
        try:
            info = await resolve(video_id)
        except HTTPException:
            raise
        except Exception:
            log.exception("Audio resolve xatosi")
            raise HTTPException(502, "Audio havolasini olib bo'lmadi")
        headers = {**info["headers"], "Range": f"bytes={start}-{end}",
                   "Accept-Encoding": "identity"}
        try:
            r = await http.get(info["url"], headers=headers)
        except httpx.HTTPError:
            r = None
        if r is not None and r.status_code in (206, 416):
            return r, info
        stream_cache.pop(video_id, None)
    raise HTTPException(502, "Audio serveri javob bermadi")


@router.get("/stream/{video_id}")
async def stream(video_id: str, request: Request, exp: int = 0, sig: str = ""):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", video_id):
        raise HTTPException(400, "Noto'g'ri ID")
    if exp < time.time() or not hmac.compare_digest(mac(f"{video_id}:{exp}").encode(), sig.encode()):
        raise HTTPException(403, "Havola eskirgan")
    if is_youtube_id(video_id):
        raise HTTPException(404, "YouTube treklari pleyerning o'zida ijro etiladi")
    try:
        info = await resolve(video_id)
    except HTTPException:
        raise
    except Exception:
        log.exception("Audio resolve xatosi")
        raise HTTPException(502, "Audio havolasini olib bo'lmadi")
    if info.get("hls"):
        return await playlist(video_id, info)
    header = request.headers.get("range")
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header or "")
    first, last = m.groups() if m else ("", "")

    if not first and last:   # bytes=-N: oxirgi N bayt
        probe, _ = await fetch_chunk(video_id, 0, 0)
        total = int(probe.headers["content-range"].split("/")[-1])
        start, end = max(total - int(last), 0), None
    else:
        start = int(first or 0)
        end = int(last) if last else None
        if end is not None and end < start:
            raise HTTPException(416, "Noto'g'ri Range")

    first_end = start + CHUNK - 1 if end is None else min(end, start + CHUNK - 1)
    r, info = await fetch_chunk(video_id, start, first_end)
    if r.status_code == 416:
        return Response(status_code=416, headers={
            "Content-Range": r.headers.get("content-range", "bytes */*")})
    total = int(r.headers["content-range"].split("/")[-1])
    end = total - 1 if end is None else min(end, total - 1)

    async def body():
        data, pos = r.content, start
        while True:
            yield data
            pos += len(data)
            if pos > end or not data:
                break
            nxt, _ = await fetch_chunk(video_id, pos, min(pos + CHUNK - 1, end))
            data = nxt.content

    headers = {"Accept-Ranges": "bytes", "Content-Length": str(end - start + 1),
               "Cache-Control": "no-store"}
    if m:
        headers["Content-Range"] = f"bytes {start}-{end}/{total}"
    return StreamingResponse(body(), status_code=206 if m else 200,
                             media_type=info["mime"], headers=headers)


def segment_url(url: str) -> str:
    return f"/segment?u={quote(url, safe='')}&sig={mac('seg:' + url)}"


async def playlist(video_id: str, info: dict) -> Response:
    """HLS ro'yxatini qaytaradi; bo'laklar /segment orqali, diskka yozilmaydi."""
    r = await http.get(info["url"], headers=info["headers"])
    if r.status_code != 200:
        stream_cache.pop(video_id, None)
        info = await resolve(video_id)
        r = await http.get(info["url"], headers=info["headers"])
    if r.status_code != 200:
        raise HTTPException(502, "Audio serveri javob bermadi")
    text, base = r.text, str(r.url)
    if "#EXT-X-KEY" in text and "METHOD=NONE" not in text:
        db.block(video_id)
        raise HTTPException(422, UNAVAILABLE)
    lines = []
    for line in text.splitlines():
        if line and not line.startswith("#"):
            line = segment_url(urljoin(base, line))
        else:
            line = re.sub(r'URI="([^"]+)"',
                          lambda m: f'URI="{segment_url(urljoin(base, m[1]))}"', line)
        lines.append(line)
    return Response("\n".join(lines), media_type="application/vnd.apple.mpegurl",
                    headers={"Cache-Control": "no-store"})


@router.get("/segment")
async def segment(u: str, sig: str):
    # faqat o'zimiz imzolagan manzillar: ochiq proksi emas
    if not hmac.compare_digest(mac("seg:" + u).encode(), sig.encode()):
        raise HTTPException(403, "Ruxsat yo'q")
    r = await http.get(u)
    if r.status_code != 200:
        raise HTTPException(502, "Bo'lak olinmadi")
    return Response(r.content, media_type=r.headers.get("content-type", "audio/mp4"))


app = FastAPI(title="Music Mini App")   # docker compose / lokal: uvicorn main:app
app.include_router(router)
