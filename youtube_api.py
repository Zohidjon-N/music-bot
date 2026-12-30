"""Rasmiy YouTube Data API orqali qidiruv (IP blokiga tushmaydi)."""
import json
import logging
import os
import re

import httpx

import db

API = "https://www.googleapis.com/youtube/v3"


def is_youtube_id(video_id: str) -> bool:
    return len(video_id) == 11 and not video_id.isdigit()


def seconds(iso: str) -> int:
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 3600 + mi * 60 + s


async def search(client: httpx.AsyncClient, query: str) -> list:
    key = os.getenv("YOUTUBE_API_KEY")
    if not key:
        logging.warning("YOUTUBE_API_KEY yo'q: YouTube qidiruvi o'chiq")
        return []
    cached = db.cache_get(query.lower())   # kvota: kuniga 100 ta qidiruv
    if cached:
        return json.loads(cached)
    headers = {"X-Goog-Api-Key": key}       # kalit URL va loglarga tushmaydi
    r = await client.get(f"{API}/search", headers=headers, params={
        "part": "id", "q": query, "type": "video", "videoCategoryId": "10",
        "videoEmbeddable": "true", "maxResults": 15})
    if r.status_code != 200:
        logging.warning("YouTube API %s: %s", r.status_code, r.text[:300])
        return []
    ids = [i["id"]["videoId"] for i in r.json().get("items", [])]
    if not ids:
        return []
    r = await client.get(f"{API}/videos", headers=headers,
                         params={"part": "snippet,contentDetails", "id": ",".join(ids)})
    if r.status_code != 200:
        return []
    tracks = [{"id": v["id"], "title": v["snippet"]["title"],
               "channel": v["snippet"]["channelTitle"],
               "duration": seconds(v["contentDetails"].get("duration")),
               "thumbnail": f"https://i.ytimg.com/vi/{v['id']}/mqdefault.jpg"}
              for v in r.json().get("items", [])]
    db.cache_set(query.lower(), json.dumps(tracks))
    return tracks
