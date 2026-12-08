@echo off
REM Offline fallback: run LeptoWatch entirely on this machine (API :8000, website :3000).
set ROOT=%~dp0..
REM weather refreshes itself every 6 h; the WER check waits 12 h so it never runs during a demo
start "LeptoWatch API" cmd /k "cd /d %ROOT%\apps\api && set LW_WER_FIRST_DELAY_HOURS=12&& python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
cd /d %ROOT%\apps\web
if not exist .next (set NEXT_PUBLIC_API_URL=http://localhost:8000&& call npm run build)
timeout /t 3 >nul
start "" http://localhost:3000
set NEXT_PUBLIC_API_URL=http://localhost:8000&& npx next start -p 3000
