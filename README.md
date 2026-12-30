---
title: Music Bot
emoji: 🎵
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: 6.34.0
python_version: 3.10.13
app_file: app.py
pinned: false
---

# 🎵 MusicPlay — Telegram Music Bot & Mini App

## Hugging Face sozlamalari
- **Secrets:** `BOT_TOKEN`, `YOUTUBE_API_KEY` (YouTube Data API v3).
- Space **public** bo'lishi kerak. Bot webhook orqali ishlaydi: boshqa joydagi (Render, lokal) botni o'chiring.
- Sevimlilar saqlanib qolishi uchun `/data` ga doimiy xotira ulang.
- YouTube treklari rasmiy pleyerda ijro etiladi, SoundCloud treklari server orqali.

Musiqani server diskiga saqlamasdan (**zero-storage**) to'g'ridan-to'g'ri striming qiladigan zamonaviy Telegram bot va Mini App pleyer.

## ✨ Imkoniyatlari
- **Zero-storage striming:** Qo'shiqlar diskka yuklanmasdan, `yt-dlp` va `httpx` orqali to'g'ridan-to'g'ri pleyerga uzatiladi (`Range` / `206 Partial Content` qo'llab-quvvatlanadi).
- **Aqlli qidiruv:** Xato yozilgan so'rovlar va kirill/lotin transliteratsiyasini tushunadi (`rapidfuzz`).
- **Telegram Mini App pleyer:** Zamonaviy interfeys, Telegram mavzusiga (Dark/Light) moslashuvchan, **Slowed (0.85x) / Normal (1.0x) / Sped Up (1.25x)** tezlik boshqaruvi.
- **Sevimlilar (❤️):** Har bir foydalanuvchining yoqtirgan qo'shiqlari SQLite bazasida (`music.db`) saqlanadi.
- **Chatga yuborish (✈️):** Qo'shiqni bitta tugma bilan Telegram chatga audio qilib yuboradi va `file_id` ni keshlab qo'yadi (keyingi safar bir zumda boradi).

## 🛠 Texnologiyalar
- **Backend:** Python, FastAPI, Uvicorn, `yt-dlp`, `httpx`, `rapidfuzz`, SQLite
- **Bot:** `aiogram 3`
- **Frontend:** HTML, CSS, Vanilla JS (`telegram-web-app.js`)
- **Deploy:** Docker, `ffmpeg`, Deno

## 📂 Loyiha tuzilishi
```text
music-bot/
├── main.py            # FastAPI backend (qidiruv, striming, sevimlilar, chatga yuborish)
├── bot.py             # aiogram 3 Telegram bot
├── db.py              # SQLite baza (favorites va file_id kesh)
├── search_utils.py    # Kirill-lotin transliteratsiya va fuzzy qidiruv
├── telegram_api.py    # Telegram Bot API orqali audio yuborish
├── static/index.html  # Telegram Mini App interfeysi
├── Dockerfile         # Deploy uchun Docker sozlamasi
├── start.sh           # Backend va botni birga ishga tushirish skripti
├── requirements.txt   # Python kutubxonalari
└── .env.example       # Muhit o'zgaruvchilari namunasi
