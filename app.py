import os
import subprocess
import threading
import time
import gradio as gr
import httpx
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
if False and cookies:
    with open("/tmp/cookies.txt", "w", encoding="utf-8") as f:
        f.write(cookies)
    os.environ["COOKIES_FILE"] = "/tmp/cookies.txt"

# 2. E hoʻomaka i ka bot ma ke kua
subprocess.Popen(["python", "bot.py"])

# 3. E hoʻomaka iā FastAPI ma ka port 8000 (me kona lifespan piha!)
def run_fastapi():
    uvicorn.run(fastapi_app, host="127.0.0.1", port=8000)

threading.Thread(target=run_fastapi, daemon=True).start()
time.sleep(2)

# 4. E hoʻopili i ka middleware ma Gradio no ka proxy ʻana i ka port 8000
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

            query = request.url.query
            target_url = f"http://127.0.0.1:8000{new_path}"
            if query:
                target_url = f"{target_url}?{query}"

            body = await request.body()
            headers = {
                k: v for k, v in request.headers.items()
                if k.lower() not in ("host", "content-length")
            }

            async with httpx.AsyncClient(timeout=60.0) as client:
                upstream = await client.request(
                    method=request.method,
                    url=target_url,
                    headers=headers,
                    content=body,
                )

            resp_headers = {
                k: v for k, v in upstream.headers.items()
                if k.lower() not in ("content-encoding", "transfer-encoding", "content-length")
            }
            return Response(
                content=upstream.content,
                status_code=upstream.status_code,
                headers=resp_headers,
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
