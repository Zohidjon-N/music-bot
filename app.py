import os
import subprocess
import threading
import time
import gradio as gr
import spaces
import uvicorn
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

# 4. ZeroGPU kutayotgan Gradio ilovasi (7860-portda)
with gr.Blocks() as demo:
    gr.HTML(
        """
        <div style="width:100%; height:100vh; margin:0; padding:0; overflow:hidden;">
            <iframe src="https://nojdihoz-music-bot.hf.space/gradio_api/call" style="display:none;"></iframe>
            <div style="text-align:center; padding:20px; font-family:sans-serif;">
                <h3>🎵 Music Bot API is Running</h3>
                <p>Mini App backend: port 8000 (FastAPI)</p>
            </div>
        </div>
        """
    )
    btn = gr.Button("GPU Check", visible=False)
    out = gr.Textbox(visible=False)
    btn.click(fn=_dummy, outputs=out)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)
