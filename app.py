import os
import subprocess
import threading
import time
import gradio as gr
import spaces
import uvicorn
from fastapi import FastAPI
from main import app as fastapi_app

@spaces.GPU
def _dummy():
    return "OK"

# 1. COOKIES_TXT ni /tmp/cookies.txt ga yozish
cookies = os.getenv("COOKIES_TXT", "")
if cookies:
    with open("/tmp/cookies.txt", "w", encoding="utf-8") as f:
        f.write(cookies)
    os.environ["COOKIES_FILE"] = "/tmp/cookies.txt"

# 2. Botni fonda ishga tushirish
subprocess.Popen(["python", "bot.py"])

# 3. FastAPI ni 8000-portda fonda ishga tushirish
def run_fastapi():
    uvicorn.run(fastapi_app, host="127.0.0.1", port=8000)

threading.Thread(target=run_fastapi, daemon=True).start()
time.sleep(2)

# 4. ZeroGPU kutayotgan Gradio ilovasi
with gr.Blocks() as demo:
    gr.Markdown("## 🎵 Music Bot API is Running")
    btn = gr.Button("GPU Check", visible=False)
    out = gr.Textbox(visible=False)
    btn.click(fn=_dummy, outputs=out)

# Gradio serverini ishga tushirish (prevent_thread_lock=True bilan)
app, local_url, share_url = demo.launch(
    server_name="0.0.0.0",
    server_port=7860,
    prevent_thread_lock=True
)

# Gradio ochgan FastAPI ilovasiga sizning main.py routelaringizni ulab qo'yamiz
# Endi /api/* va /static/* so'rovlari to'g'ridan-to'g'ri ishlaydi!
demo.app.mount("/miniapp", fastapi_app)

# Jarayon to'xtab qolmasligi uchun ushlab turamiz
while True:
    time.sleep(60)
