import os
import subprocess
import gradio as gr
import spaces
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

# Gradio ilovasini yaratib, FastAPI ga /gradio yo'li bilan ulaymiz
with gr.Blocks() as demo:
    gr.Markdown("Music Bot API is running.")
    btn = gr.Button("Check", visible=False)
    out = gr.Textbox(visible=False)
    btn.click(fn=_dummy, outputs=out)

# Hugging Face / uvicorn o'zi 'app' ni 7860 portida ko'taradi
app = gr.mount_gradio_app(fastapi_app, demo, path="/gradio")
