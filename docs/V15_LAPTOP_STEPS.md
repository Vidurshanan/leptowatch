# v15: steps that need the team laptop (internet, Earth Engine, your own tokens)

Run from `Downloads\leptowatch_finals\leptowatch` after applying the v15 patch. None of these change the frozen model.

## 1. GloFAS river discharge (about 2 minutes)
```
cd apps\api
python -m app.live.refresh river-backfill
python -m app.live.refresh river
cd ..\..
python scripts\river_link.py
python scripts\river_link.py --ablation
```
`river_link.py` writes `data/staging/model_experiments/river_link.json`. The rule for using the river in
Detector D was fixed before running it (precision at least the tiers', +1 point recall, at most 0.5 extra
false alarms per district-year). If it says `context_only`, river discharge stays a shown context line. Either
result is fine to present: it is a test, not a promise.

## 2. MOH-area exposure ranking (Earth Engine, about 5 minutes)
```
pip install earthengine-api
earthengine authenticate
python scripts\gee_moh_exposure.py --project YOUR_EE_PROJECT
```
Writes `data/moh/moh_exposure.csv`; the Response desk then ranks MOH areas inside each district.

## 3. Satellite rainfall cross-check (IMERG and CHIRPS) (optional)
In Colab or Python with earthengine-api:
```python
from leptowatch.data import gee
gee.init('YOUR_EE_PROJECT')
gee.export_rain(2007); gee.export_imerg(2007)
gee.task_status()
```
Copy `lw_rain_*.csv` and `lw_imerg_*.csv` from Drive folder `LeptoWatch_ee` into `data\raw\ee\`, then
`python scripts\rain_crosscheck.py`. Archived GFS forecasts: `gee.export_gfs(2016)` (stretch; the live
7-day forecast already comes from Open-Meteo ECMWF).

## 4. Team-group sending (Telegram / email), rehearsal only
PowerShell, in the window that starts the API (values stay on your laptop, never in git):
```
$env:LW_TEAM_TELEGRAM_TOKEN = "123456:ABC..."      # your own bot from @BotFather
$env:LW_TEAM_TELEGRAM_CHAT_ID = "-100..."          # your team group (add the bot to it first)
$env:LW_TEAM_EMAIL_TO = "team-mailbox@example.com"
$env:LW_SMTP_HOST = "smtp.gmail.com"; $env:LW_SMTP_PORT = "465"
$env:LW_SMTP_USER = "you@gmail.com"; $env:LW_SMTP_PASS = "your 16-letter app password"
uvicorn app.main:app --port 8000
```
To find the group chat id: add the bot, send a message in the group, open
`https://api.telegram.org/bot<TOKEN>/getUpdates` and read `chat.id`.
The Response desk then shows "Send to team group". The Telegram message has an Acknowledge button; presses
are logged within a minute. If an alert sent to the group is not acknowledged within 48 h, one escalation
message goes to the same group. Health offices are never messaged.

## 5. GitHub Actions (weekly update + heartbeat)
`.github/workflows/weekly.yml` (Mondays 08:00 Sri Lanka) and `heartbeat.yml` (daily). GitHub runs scheduled
workflows only from the default branch, so either merge these two files into `main` or set the default
branch to `finals-deploy`. In the repo settings add secrets `LW_TEAM_TELEGRAM_TOKEN` and
`LW_TEAM_TELEGRAM_CHAT_ID` (for failure messages) and the variable `LW_API_URL` (your Render URL).
Use either Actions or the Windows Task Scheduler for the weekly push, not both.
