FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -u 1000 -m app && mkdir -p data && chown app data
USER app
ENV PYTHONUNBUFFERED=1 XDG_CACHE_HOME=/app/data/cache
CMD ["bash", "start.sh"]
