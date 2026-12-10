# LeptoWatch weekly update: fetch the newest rain and WER reports, rebuild the forecast inputs,
# and publish ONLY those data files so Render and Vercel redeploy with this week's data.
# Run by hand, or let Windows Task Scheduler run it every Monday (see the runbook, step 8d):
#   powershell -ExecutionPolicy Bypass -File "$HOME\Downloads\leptowatch_finals\leptowatch\scripts\weekly_update.ps1"
#
# Safety rules:
#   * stops (exit 1) if the rainfall refresh or the feature rebuild fails, and pushes nothing;
#   * a failed WER step keeps the current case table (allowed) and is reported;
#   * refuses to run if anything is already staged, and commits only the data files listed below,
#     so unrelated work in progress can never be swept into its commit;
#   * pushes only from the finals-deploy branch, never with --force.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"
$env:GIT_PAGER = "cat"
$log = Join-Path $root "data\live\weekly_update.log"
$dataPaths = @(
  "data/live/env_daily.csv.gz", "data/live/env_meta.json", "data/live/river_daily.csv.gz", "data/live/river_meta.json", "data/processed/river_weekly.csv", "data/live/refresh_log.json", "data/live/forecast_ledger.jsonl", "data/live/case_freshness.json",
  "data/processed/features.parquet", "data/processed/cases_weekly.csv", "data/diseases"
)

function Finish($code, $msg) { Write-Host $msg; Stop-Transcript | Out-Null; exit $code }

Start-Transcript -Path $log -Append | Out-Null
Set-Location $root

git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { Finish 1 "STOPPED: files are already staged in git. Commit or unstage them (git restore --staged .) first. Nothing was changed." }
$branch = (git rev-parse --abbrev-ref HEAD).Trim()

Set-Location (Join-Path $root "apps\api")
python -m app.live.refresh env
if ($LASTEXITCODE -ne 0) { Finish 1 "STOPPED: the rainfall refresh failed (see above). Nothing was committed or pushed." }

python -m app.live.refresh river
if ($LASTEXITCODE -ne 0) { Write-Host "WARNING: GloFAS river step failed; keeping the previous river data and continuing." }

python -m app.live.refresh wer
if ($LASTEXITCODE -ne 0) { Write-Host "WARNING: WER step failed; keeping the current case table and continuing." }

python -m app.live.refresh features
if ($LASTEXITCODE -ne 0) { Finish 1 "STOPPED: the feature rebuild failed (see above). Nothing was committed or pushed." }

Set-Location $root
if ($branch -ne "finals-deploy") { Finish 0 "On branch $branch, not finals-deploy: data refreshed locally, nothing committed or pushed." }
$existing = @($dataPaths | Where-Object { Test-Path $_ })
git add -f -- $existing
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Finish 0 "No data changes to publish." }
git commit -m ("Weekly data update " + (Get-Date -Format "yyyy-MM-dd")) -- $existing
if ($LASTEXITCODE -ne 0) { Finish 1 "STOPPED: git commit failed." }
git push origin finals-deploy
if ($LASTEXITCODE -ne 0) { Finish 1 "Push failed (the commit is saved locally). Run: git pull origin finals-deploy, then git push origin finals-deploy" }
Finish 0 "Pushed. Render and Vercel redeploy from finals-deploy in a few minutes."
