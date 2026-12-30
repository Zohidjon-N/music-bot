import httpx

# Ochiq Piped va Cobalt instansiyalari (biri ishlamasa, keyingisiga o'tadi)
PIPED_INSTANCES = [
    "https://pipedapi.kavin.rocks",
    "https://pipedapi.tokhmi.xyz",
    "https://pipedapi.moomoo.me",
]

COBALT_INSTANCES = [
    "https://api.cobalt.tools",
]


async def search_youtube_piped(query: str, limit: int = 10) -> list[dict]:
    """Piped API orqali YouTube'dan rasmiy qo'shiqlarni qidirish (IP blok va PO Tokensiz)"""
    async with httpx.AsyncClient(timeout=10.0) as client:
        for base_url in PIPED_INSTANCES:
            try:
                resp = await client.get(
                    f"{base_url}/search",
                    params={"q": query, "filter": "music_songs"},
                )
                if resp.status_code != 200:
                    continue

                data = resp.json()
                items = data.get("items", [])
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
                continue
    return []


async def get_audio_url_cobalt(video_id: str) -> str | None:
    """Cobalt API orqali YouTube video_id dan to'g'ridan-to'g'ri audio stream URL olish"""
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
    async with httpx.AsyncClient(timeout=15.0) as client:
        for base_url in COBALT_INSTANCES:
            try:
                resp = await client.post(f"{base_url}/", json=payload, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("url"):
                        return data["url"]
            except Exception as e:
                print(f"[Cobalt error on {base_url}]: {e}")
                continue
    return None


async def get_audio_url_piped(video_id: str) -> str | None:
    """Zaxira: Piped API'ning o'zidan audio stream URL olish"""
    async with httpx.AsyncClient(timeout=10.0) as client:
        for base_url in PIPED_INSTANCES:
            try:
                resp = await client.get(f"{base_url}/streams/{video_id}")
                if resp.status_code != 200:
                    continue
                data = resp.json()
                audio_streams = data.get("audioStreams", [])
                if not audio_streams:
                    continue
                # Eng yaxshi sifatli m4a/mp3 oqimni tanlash
                audio_streams.sort(key=lambda x: x.get("bitrate", 0), reverse=True)
                return audio_streams[0].get("url")
            except Exception as e:
                print(f"[Piped stream error on {base_url}]: {e}")
                continue
    return None


async def get_youtube_audio_stream(video_id: str) -> str | None:
    """Avval Cobalt'dan, o'xshamasa Piped'dan audio URL oladi"""
    url = await get_audio_url_cobalt(video_id)
    if url:
        return url
    return await get_audio_url_piped(video_id)
