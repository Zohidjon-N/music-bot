"""Hugging Face Spaces (ZeroGPU) kirish nuqtasi: bitta jarayon, bot webhook orqali."""
import spaces  # birinchi import bo'lishi kerak

import asyncio
import hmac
import logging
import os
import time

os.environ.setdefault("GRADIO_SSR_MODE", "false")
os.environ["API_URL"] = "http://127.0.0.1:7860"
HOST = os.getenv("SPACE_HOST", "").split(",")[0]
if HOST:
    os.environ.setdefault("WEBAPP_URL", f"https://{HOST}")
if os.path.isdir("/data") and os.access("/data", os.W_OK):
    os.environ.setdefault("DB_PATH", "/data/music.db")   # doimiy xotira ulangan bo'lsa

import gradio as gr
import httpx
from aiogram import Bot
from fastapi import Header, HTTPException, Request

from bot import TOKEN, dp
from main import router
from telegram_api import mac

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
SECRET = mac("webhook")
app = gr.Server()
app.include_router(router)
tasks: set = set()
bot = None


@spaces.GPU
def gpu_stub():
    """ZeroGPU ishga tushishda kamida bitta GPU funksiya talab qiladi."""
    return "ok"


app.api(name="gpu_stub")(gpu_stub)


@app.post("/tg/webhook")
async def webhook(request: Request, x_telegram_bot_api_secret_token: str = Header("")):
    global bot
    if not hmac.compare_digest(x_telegram_bot_api_secret_token.encode(), SECRET.encode()):
        raise HTTPException(403)
    bot = bot or Bot(TOKEN)
    # Telegram'ga darhol javob beramiz, aks holda update'ni qayta yuboradi
    task = asyncio.create_task(dp.feed_raw_update(bot, await request.json()))
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return {"ok": True}


def set_webhook():
    if not (TOKEN and HOST):
        logging.warning("BOT_TOKEN yoki SPACE_HOST yo'q: webhook o'rnatilmadi")
        return
    try:
        r = httpx.post(f"https://api.telegram.org/bot{TOKEN}/setWebhook", timeout=30,
                       json={"url": f"https://{HOST}/tg/webhook", "secret_token": SECRET,
                             "allowed_updates": ["message"]})
        logging.info("setWebhook: %s", r.json().get("description"))
    except (httpx.HTTPError, ValueError) as e:
        logging.error("setWebhook ishlamadi: %s", type(e).__name__)


app.launch(server_name="0.0.0.0", server_port=7860, prevent_thread_lock=True)
set_webhook()
while True:
    time.sleep(3600)
