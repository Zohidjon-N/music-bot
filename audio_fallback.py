import httpx

# Ochiq Piped, Invidious va Cobalt instansiyalari
PIPED_INSTANCES = [
    "https://pipedapi.r4fo.com",
    "https://pipedapi.adminforge.de",
    "https://pipedapi.kavin.rocks",
]

INVIDIOUS_INSTANCES = [
    "https://inv.nadeko.net",
    "https://invidious.nerdvpn.de",
    "https://yewtu.be",
]

COBALT_INSTANCES = [
    "https://api.cobalt.tools",
]


async def search_youtube_piped(query: str, limit: int = 10) -> list[dict]:
    """Avval Piped API, ishlamasa Invidious API orqali YouTube'dan qidirish."""
    async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
        # 1. Piped
        for base_url in PIPED_INSTANCES:
            try:
                resp = await client.get(
                    f"{base_url}/search",
                    params={"q": query, "filter": "music_songs"},
                )
                if resp.status_code != 200 or "application/json" not in resp.headers.get("content-type", ""):
                    continue

                items = resp.json().get("items", [])
                results = []
                for item in items:
                    url = item.get("url", "")
                    if "/watch?v=" not in url:
                        continue
                    video_id = url.split("v=")[-1].split("&")[0]
                    results.append({
                        "id": video_id,
                        "title": item.get("title", "Unknown"),
                        "artist": item.get("uploaderName", "Unknown Artist"),
                        "duration": item.get("duration", 0),
                        "thumbnail": item.get("thumbnail", ""),
                        "source": "youtube_piped",
                    })
                    if len(results) >= limit:
                        break
                if results:
                    return results
            except Exception as e:
                print(f"[Piped search error on {base_url}]: {e}")

        # 2. Invidious (Piped ishlamasa)
        for base_url in INVIDIOUS_INSTANCES:
            try:
                resp = await client.get(
                    f"{base_url}/api/v1/search",
                    params={"q": query, "type": "video"},
                )
                if resp.status_code != 200 or "application/json" not in resp.headers.get("content-type", ""):
                    continue

                items = resp.json()
                results = []
                for item in items:
                    video_id = item.get("videoId")
                    if not video_id:
                        continue
                    results.append({
                        "id": video_id,
                        "title": item.get("title", "Unknown"),
                        "artist": item.get("author", "Unknown Artist"),
                        "duration": item.get("lengthSeconds", 0),
                        "thumbnail": f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
                        "source": "youtube_invidious",
                    })
                    if len(results) >= limit:
                        break
                if results:
                    return results
            except Exception as e:
                print(f"[Invidious search error on {base_url}]: {e}")

    return []


async def get_audio_url_cobalt(video_id: str) -> str | None:
    """Cobalt API orqali YouTube video_id dan to'g'ridan-to'g'ri audio URL olish."""
    yt_url = f"https://www.youtube.com/watch?v={video_id}"
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    payload = {
        "url": yt_url,
        "downloadMode": "audio",
        "audioFormat": "mp3",
    }
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        for base_url in COBALT_INSTANCES:
            try:
                resp = await client.post(f"{base_url}/", json=payload, headers=headers)
                if resp.status_code == 200 and "application/json" in resp.headers.get("content-type", ""):
                    data = resp.json()
                    if data.get("url"):
                        return data["url"]
            except Exception as e:
                print(f"[Cobalt error on {base_url}]: {e}")
    return None


async def get_audio_url_piped(video_id: str) -> str | None:
    """Zaxira: Piped API'ning o'zidan audio stream URL olish."""
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
        for base_url in PIPED_INSTANCES:
            try:
                resp = await client.get(f"{base_url}/streams/{video_id}")
                if resp.status_code != 200 or "application/json" not in resp.headers.get("content-type", ""):
                    continue
                audio_streams = resp.json().get("audioStreams", [])
                if not audio_streams:
                    continue
                audio_streams.sort(key=lambda x: x.get("bitrate", 0), reverse=True)
                return audio_streams[0].get("url")
            except Exception as e:
                print(f"[Piped stream error on {base_url}]: {e}")
    return None


async def get_audio_url_invidious(video_id: str) -> str | None:
    """Zaxira: Invidious API'dan audio stream URL olish."""
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
        for base_url in INVIDIOUS_INSTANCES:
            try:
                resp = await client.get(f"{base_url}/api/v1/videos/{video_id}")
                if resp.status_code != 200 or "application/json" not in resp.headers.get("content-type", ""):
                    continue
                formats = resp.json().get("adaptiveFormats", [])
                audio_formats = [f for f in formats if f.get("type", "").startswith("audio/")]
                if not audio_formats:
                    continue
                audio_formats.sort(key=lambda x: int(x.get("bitrate", 0) or 0), reverse=True)
                return audio_formats[0].get("url")
            except Exception as e:
                print(f"[Invidious stream error on {base_url}]: {e}")
    return None


async def get_youtube_audio_stream(video_id: str) -> str | None:
    """Avval Cobalt, keyin Piped, oxirida Invidious orqali audio URL oladi."""
    for func in (get_audio_url_cobalt, get_audio_url_piped, get_audio_url_invidious):
        url = await func(video_id)
        if url:
            return url
    return None
