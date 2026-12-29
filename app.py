import os
import subprocess
import gradio as gr
import spaces
import uvicorn
from main import app as fastapi_app

@spaces.GPU
def _dummy():
    return "OK"

# Agar HF Secret orqali COOKIES_TXT berilgan bo'lsa, /tmp/cookies.txt ga yozamiz
cookies = os.getenv("COOKIES_TXT", "")
if cookies:
    with open("/tmp/cookies.txt", "w", encoding="utf-8") as f:
        f.write(cookies)
    os.environ["COOKIES_FILE"] = "/tmp/cookies.txt"

# Botni fon rejimida ishga tushiramiz
subprocess.Popen(["python", "bot.py"])

# Gradio ilovasini yaratib, FastAPI ga /gradio yo'li bilan ulaymiz (ZeroGPU startup tekshiruvi uchun)
with gr.Blocks() as demo:
    gr.Markdown("Music Bot API is running.")
    btn = gr.Button("Check", visible=False)
    out = gr.Textbox(visible=False)
    btn.click(fn=_dummy, outputs=out)

app = gr.mount_gradio_app(fastapi_app, demo, path="/gradio")

# FastAPI + Gradio ni HF kutayotgan 7860 portida ishga tushiramiz
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)
