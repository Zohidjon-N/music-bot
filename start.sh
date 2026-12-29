#!/usr/bin/env bash
set -e
export PORT="${PORT:-8000}"
export API_URL="http://127.0.0.1:$PORT"

uvicorn main:app --host 0.0.0.0 --port "$PORT" &
python bot.py &

# bittasi to'xtasa, konteyner ham to'xtaydi va hosting uni qayta yoqadi
trap 'kill $(jobs -p) 2>/dev/null' EXIT
wait -n
exit 1
