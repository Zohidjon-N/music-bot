"""FastAPI backend: qidiruv va diskka yozmasdan striming."""
import asyncio
import hmac
import logging
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import yt_dlp
from dotenv import load_dotenv

load_dotenv()   # db va boshqa modullar .env ni o'qishidan oldin
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

import db
from audio_fallback import get_youtube_audio_stream, search_youtube_piped
from search_utils import fuzzy_search, normalize_text
from telegram_api import current_user, deliver_quietly, mac, search_access, signed
from ytdl import ydl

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


def refine(query: str) -> str:
    """Qisqa, umumiy so'rovga 'music' qo'shadi."""
    words = normalize_text(query).split()
    if len(words) <= 2 and not {"music", "song", "remix", "audio"} & set(words):
        return f"{query} music"
    return query


def clean_results(query: str, tracks: list) -> list:
    wanted = JUNK.search(normalize_text(query))
    good = [t for t in tracks if 60 <= t["duration"] <= 900
            and (wanted or not JUNK.search(normalize_text(f"{t['title']} {t['channel']}")))]
    # rasmiy manbalar yuqorida
    good.sort(key=lambda t: not (t["channel"].endswith("- Topic")
                                 or "official" in f"{t['title']} {t['channel']}".lower()))
    return good


def is_youtube_id(video_id: str) -> bool:
    """YouTube ID odatda 11 ta belgidan iborat va faqat raqam emas."""
    return len(video_id) == 11 and not video_id.isdigit()


def yt_search(query: str) -> list:
    """Zaxira (fallback): SoundCloud orqali qidiruv."""
    opts = {"quiet": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"scsearch25:{refine(query)}", download=False)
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
            "stream_url": f"/stream/{vid}",
        })
    return clean_results(query, tracks)[:15]


async def hybrid_search(query: str) -> list:
    """Avval Piped (YouTube rasmiy treklari), bo'lmasa SoundCloud."""
    tracks = []
    try:
        piped_items = await search_youtube_piped(query, limit=15)
        for item in piped_items:
            vid = str(item["id"])
            tracks.append({
                "id": vid,
                "title": item.get("title") or "Nomsiz",
                "channel": item.get("artist") or "",
                "duration": int(item.get("duration") or 0),
                "thumbnail": item.get("thumbnail") or f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
                "stream_url": f"/stream/{vid}",
            })
        tracks = clean_results(query, tracks)
    except Exception:
        log.exception("Piped qidiruvida xatolik")

    # Agar Piped ishlamasa yoki hech narsa topmasa -> SoundCloud
    if not tracks:
        tracks = await asyncio.to_thread(yt_search, query)
    return tracks[:15]


def sc_resolve(video_id: str) -> dict:
    """SoundCloud ID dan audio URL olish."""
    opts = {
        "skip_download": True,
        "format": "bestaudio[protocol^=http]/bestaudio/best",
    }
    with ydl(**opts) as y:
        info = y.extract_info(f"https://api.soundcloud.com/tracks/{video_id}", download=False)
    mime = {"m4a": "audio/mp4", "mp4": "audio/mp4", "webm": "audio/webm"}
    return {"url": info["url"], "headers": dict(info.get("http_headers") or {}),
            "mime": mime.get(info.get("ext"), "application/octet-stream")}


async def yt_or_sc_resolve(video_id: str) -> dict:
    """YouTube ID bo'lsa Cobalt/Piped orqali, SoundCloud ID bo'lsa yt-dlp orqali yechadi."""
    if is_youtube_id(video_id):
        url = await get_youtube_audio_stream(video_id)
        if not url:
            raise RuntimeError("Cobalt va Piped audio bermadi")
        return {
            "url": url,
            "headers": {"User-Agent": "Mozilla/5.0"},
            "mime": "audio/mpeg",
        }
    return await asyncio.to_thread(sc_resolve, video_id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    app.state.http = httpx.AsyncClient(timeout=30, follow_redirects=True)
    yield
    await app.state.http.aclose()


app = FastAPI(title="Music Mini App", lifespan=lifespan)


@app.get("/")
async def index():
    return FileResponse(INDEX)


@app.get("/search", dependencies=[Depends(search_access)])
async def search(q: str = Query(..., min_length=1, max_length=100)):
    key = normalize_text(q)
    if not key:
        return {"results": []}
    results = cache_get(search_cache, key)
    if results is None:
        try:
            results = await hybrid_search(q.strip())
            if not results and key != q.strip().lower():
                results = await hybrid_search(key)
        except Exception:
            log.exception("Qidiruv xatosi")
            results = []
            if not fuzzy_search(q, library):
                raise HTTPException(502, "Musiqa qidiruvi ishlamadi")
        if results:
            cache_set(search_cache, key, results)
            for t in results:
                library[t["id"]] = t
            while len(library) > MAX_ITEMS:
                library.pop(next(iter(library)))
    ids = {t["id"] for t in results}
    extra = [t for t in fuzzy_search(q, library) if t["id"] not in ids]
    return {"results": [signed(t) for t in results + extra]}


class Song(BaseModel):
    user_id: int
    video_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    title: str = Field(max_length=300)
    channel: str = Field("", max_length=200)


class Favorite(Song):
    duration: int = 0


def same_user(user_id: int, real: int):
    if user_id != real:
        raise HTTPException(403, "Ruxsat yo'q")


@app.get("/favorites/{user_id}")
def get_favorites(user_id: int, real: int = Depends(current_user)):
    same_user(user_id, real)
    return {"results": [signed(t) for t in db.list_favorites(user_id)]}


@app.post("/favorites")
def add_favorite(song: Favorite, real: int = Depends(current_user)):
    same_user(song.user_id, real)
    db.add_favorite(real, song.video_id, song.title, song.channel, song.duration,
                    f"https://i.ytimg.com/vi/{song.video_id}/mqdefault.jpg")
    return {"ok": True}


@app.delete("/favorites/{user_id}/{video_id}")
def remove_favorite(user_id: int, video_id: str, real: int = Depends(current_user)):
    same_user(user_id, real)
    db.delete_favorite(user_id, video_id)
    return {"ok": True}


@app.post("/send-to-chat", status_code=202)
async def send_to_chat(song: Song, tasks: BackgroundTasks, real: int = Depends(current_user)):
    same_user(song.user_id, real)
    tasks.add_task(deliver_quietly, real, song.video_id, song.title, song.channel)
    return {"ok": True}


inflight: dict = {}


async def resolve(video_id: str) -> dict:
    """Bir qo'shiqqa parallel so'rovlar bitta extraction'ni kutadi."""
    if info := cache_get(stream_cache, video_id):
        return info
    task = inflight.get(video_id)
    if not task:
        task = inflight[video_id] = asyncio.create_task(yt_or_sc_resolve(video_id))
        task.add_done_callback(lambda _: inflight.pop(video_id, None))
    info = await asyncio.shield(task)
    cache_set(stream_cache, video_id, info)
    return info


async def fetch_chunk(video_id: str, start: int, end: int):
    """[start, end] bo'lagini oladi. Havola eskirgan bo'lsa bir marta yangilaydi."""
    for attempt in range(2):
        try:
            info = await resolve(video_id)
        except Exception:
            log.exception("Audio resolve xatosi")
            raise HTTPException(502, "Audio havolasini olib bo'lmadi")
        headers = {**info["headers"], "Range": f"bytes={start}-{end}",
                   "Accept-Encoding": "identity"}
        try:
            r = await app.state.http.get(info["url"], headers=headers)
        except httpx.HTTPError:
            r = None
        if r is not None and r.status_code in (206, 416):
            return r, info
        stream_cache.pop(video_id, None)
    raise HTTPException(502, "Audio serveri javob bermadi")


@app.get("/stream/{video_id}")
async def stream(video_id: str, request: Request, exp: int = 0, sig: str = ""):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", video_id):
        raise HTTPException(400, "Noto'g'ri ID")
    if exp < time.time() or not hmac.compare_digest(mac(f"{video_id}:{exp}").encode(), sig.encode()):
        raise HTTPException(403, "Havola eskirgan")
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
