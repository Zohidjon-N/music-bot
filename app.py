import os
import subprocess
import gradio as gr
import spaces
from starlette.responses import Response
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

demo.queue()
app = gr.routes.App.create_app(demo)

FASTAPI_PREFIXES = ("/miniapp", "/search", "/favorites", "/send-to-chat", "/stream", "/static")

@app.middleware("http")
async def route_to_fastapi(request, call_next):
    path = request.url.path
    if path.startswith(FASTAPI_PREFIXES):
        scope = dict(request.scope)
        if path.startswith("/miniapp"):
            new_path = path[len("/miniapp"):] or "/"
        else:
            new_path = path
        scope["path"] = new_path
        scope["raw_path"] = new_path.encode()
        scope["root_path"] = ""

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
            headers={k.decode(): v.decode() for k, v in headers},
        )
    return await call_next(request)

demo.launch(
    server_name="0.0.0.0",
    server_port=7860,
    ssr_mode=False,
)
