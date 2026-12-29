import os
import subprocess
import uvicorn
from main import app as fastapi_app

try:
    import spaces
    @spaces.GPU
    def _dummy():
        pass
except ImportError:
    pass

# Agar HF Secret orqali COOKIES_TXT berilgan bo'lsa, /tmp/cookies.txt ga yozamiz
cookies = os.getenv("COOKIES_TXT", "")
if cookies:
    with open("/tmp/cookies.txt", "w", encoding="utf-8") as f:
        f.write(cookies)
    os.environ["COOKIES_FILE"] = "/tmp/cookies.txt"

# Botni fon rejimida ishga tushiramiz
subprocess.Popen(["python", "bot.py"])

# FastAPI ni HF kutayotgan 7860 portida ishga tushiramiz
if __name__ == "__main__":
    uvicorn.run(fastapi_app, host="0.0.0.0", port=7860)
