"""yt-dlp uchun yagona kirish: cookie va parallel ishlar cheklovi."""
import os
import shutil
import tempfile
import threading
from contextlib import contextmanager

import yt_dlp

RENDER = "/etc/secrets/cookies.txt"
SLOTS = threading.BoundedSemaphore(int(os.getenv("YTDLP_SLOTS", "2")))


@contextmanager
def ydl(**opts):
    cookies = os.getenv("COOKIES_FILE") or (RENDER if os.path.isfile(RENDER) else "cookies.txt")
    with SLOTS, tempfile.TemporaryDirectory() as tmp:
        if os.path.isfile(cookies) and os.path.getsize(cookies):
            # copyfile: read-only ruxsatni nusxaga ko'chirmaydi
            opts["cookiefile"] = shutil.copyfile(cookies, f"{tmp}/c.txt")
        with yt_dlp.YoutubeDL({"quiet": True, "noplaylist": True,
                               "socket_timeout": 20, **opts}) as y:
            yield y


UNAVAILABLE = "Bu trek SoundCloud'da himoyalangan (DRM) yoki to'liq emas"


def is_permanent(error: Exception) -> bool:
    """Qayta urinishdan foyda yo'q xatolar."""
    text = str(error)
    return "DRM protected" in text or "Requested format is not available" in text
