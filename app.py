import os
import subprocess
import threading
import time
import gradio as gr
import spaces
import uvicorn
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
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

# 3. Gradio ilovasi (ZeroGPU tekshiruvi uchun)
with gr.Blocks() as demo:
    gr.Markdown("## 🎵 Music Bot API is Running")
    btn = gr.Button("GPU Check", visible=False)
    out = gr.Textbox(visible=False)
    btn.click(fn=_dummy, outputs=out)

# 4. Gradio'ni FastAPI ichiga /gradio yo'li bilan ulaymiz
app = gr.mount_gradio_app(fastapi_app, demo, path="/gradio")

if __name__ == "__main__":
    # Avval ZeroGPU ni qoniqtirish uchun demo.queue() ni ishga tushiramiz
    demo.queue()
    uvicorn.run(app, host="0.0.0.0", port=7860)
