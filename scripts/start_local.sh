#!/usr/bin/env bash
# Offline fallback: run LeptoWatch entirely on this machine (API :8000, website :3000).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/apps/api"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT
cd "$ROOT/apps/web"
[ -d .next ] || NEXT_PUBLIC_API_URL=http://localhost:8000 npm run build
echo "LeptoWatch: open http://localhost:3000"
NEXT_PUBLIC_API_URL=http://localhost:8000 npx next start -p 3000
