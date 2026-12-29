import os
import subprocess
import time
import gradio as gr
import spaces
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

# 3. ZeroGPU kutayotgan Gradio ilovasi
with gr.Blocks() as demo:
    gr.Markdown("## 🎵 Music Bot API is Running")
    btn = gr.Button("GPU Check", visible=False)
    out = gr.Textbox(visible=False)
    btn.click(fn=_dummy, outputs=out)

# 4. Gradio serverini ishga tushirishdan OLDIN, Starlette middleware orqali /miniapp ni fastapi_app ga yo'naltiramiz
app, local_url, share_url = demo.launch(
    server_name="0.0.0.0",
    server_port=7860,
    prevent_thread_lock=True
)

# Middleware barcha route keshlaridan OLDIN ishlaydi!
@app.middleware("http")
async def route_miniapp(request, call_next):
    path = request.url.path
    if path.startswith("/miniapp"):
        # /miniapp prefiksini olib tashlab, fastapi_app ga uzatamiz
        scope = dict(request.scope)
        new_path = path[len("/miniapp"):] or "/"
        scope["path"] = new_path
        scope["raw_path"] = new_path.encode()
        
        from starlette.responses import Response
        status_code = 200
        headers = []
        body_parts = []

        async def send(message):
            nonlocal status_code, headers
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = message.get("headers", [])
            elif message["type"] == "http.response.body":
                body_parts.append(message.get("body", b""))

        await fastapi_app(scope, request.receive, send)
        return Response(
            content=b"".join(body_parts),
            status_code=status_code,
            headers={k.decode(): v.decode() for k, v in headers}
        )
    return await call_next(request)

while True:
    time.sleep(60)
