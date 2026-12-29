"""Telegram bot (aiogram 3)."""
import asyncio
import html
import logging
import os
from urllib.parse import urlencode

import httpx
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from dotenv import load_dotenv

from telegram_api import BOT_KEY

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
dp = Dispatcher()


def button(text: str, **params) -> InlineKeyboardButton:
    url = WEBAPP_URL + "/" + (f"?{urlencode(params)}" if params else "")
    return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=url))


@dp.message(CommandStart(), F.chat.type == "private")
async def start(message: Message):
    name = html.escape(message.from_user.first_name)
    await message.answer(
        f"Salom, <b>{name}</b>! 👋\n\nQo'shiq yoki ijrochi nomini yozing, "
        "yoki pleyerni ochib qidiring.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[button("🎵 Musiqa pleyerni ochish")]]),
    )


@dp.message(F.text, ~F.text.startswith("/"), F.chat.type == "private")
async def find(message: Message):
    query = message.text.strip()[:100]
    wait = await message.answer("🔎 Qidirilmoqda...")
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            r = await client.get(f"{API_URL}/search", params={"q": query},
                                 headers={"X-Bot-Key": BOT_KEY})
            r.raise_for_status()
            results = r.json()["results"][:8]
    except Exception:
        logging.exception("Qidiruv xatosi")
        await wait.edit_text("Qidiruv ishlamadi. Server yoqilganini tekshiring.")
        return
    if not results:
        await wait.edit_text("Hech narsa topilmadi. Boshqacha yozib ko'ring.")
        return
    rows = []
    for t in results:
        m, s = divmod(t["duration"], 60)
        rows.append([button(f"▶️ {t['title'][:48]} ({m}:{s:02d})", q=query, play=t["id"])])
    await wait.edit_text("Topilgan qo'shiqlar:",
                         reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def main():
    if not TOKEN or not WEBAPP_URL.startswith("https://"):
        raise SystemExit(".env faylida BOT_TOKEN va https:// bilan WEBAPP_URL bo'lishi kerak")
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(Bot(TOKEN))


if __name__ == "__main__":
    asyncio.run(main())
