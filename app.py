import os
import subprocess
import threading
import time
import gradio as gr
import spaces
import uvicorn
from fastapi.responses import FileResponse
from starlette.responses import Response
from main import app as fastapi_app, INDEX

@spaces.GPU
def _dummy():
    return "OK"

# 1. E kākau iā COOKIES_TXT i loko o /tmp/cookies.txt
cookies = os.getenv("COOKIES_TXT", "")
if cookies:
    with open("/tmp/cookies.txt", "w", encoding="utf-8") as f:
        f.write(cookies)
    os.environ["COOKIES_FILE"] = "/tmp/cookies.txt"

# 2. E hoʻomaka i ka bot ma ke kua
subprocess.Popen(["python", "bot.py"])

# 3. E hoʻomaka iā FastAPI ma ka port 8000
def run_fastapi():
    uvicorn.run(fastapi_app, host="127.0.0.1", port=8000)

threading.Thread(target=run_fastapi, daemon=True).start()
time.sleep(2)

# 4. E hoʻopili i ka middleware i ka wā e hana ai ʻo Gradio i ka app
_orig_create_app = gr.routes.App.create_app
FASTAPI_PREFIXES = ("/miniapp", "/search", "/favorites", "/send-to-chat", "/stream", "/static")

def _patched_create_app(*args, **kwargs):
    app = _orig_create_app(*args, **kwargs)

    @app.middleware("http")
    async def route_to_fastapi(request, call_next):
        path = request.url.path
        if path.startswith(FASTAPI_PREFIXES):
            new_path = path[len("/miniapp"):] or "/" if path.startswith("/miniapp") else path
            if new_path == "/":
                return FileResponse(INDEX)

            scope = dict(request.scope)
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

    return app

gr.routes.App.create_app = _patched_create_app

# 5. ʻO ka polokalamu Gradio no ZeroGPU
with gr.Blocks() as demo:
    gr.Markdown("## 🎵 Music Bot API is Running")
    btn = gr.Button("GPU Check", visible=False)
    out = gr.Textbox(visible=False)
    btn.click(fn=_dummy, outputs=out)

demo.queue()
demo.launch(
    server_name="0.0.0.0",
    server_port=7860,
    ssr_mode=False,
)
