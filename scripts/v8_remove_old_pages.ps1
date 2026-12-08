# Patch v8 retires the pre-finals "technical appendix" pages. A zip cannot delete files,
# so run this once from the leptowatch folder after Expand-Archive:
#   powershell -ExecutionPolicy Bypass -File scripts\v8_remove_old_pages.ps1
$paths = @(
  "apps\web\src\app\(platform)",
  "apps\web\src\app\favicon.ico",
  "apps\web\src\components\charts",
  "apps\web\src\components\layout",
  "apps\web\src\components\maps",
  "apps\web\src\components\simulator",
  "apps\web\src\lib\nav.ts"
)
foreach ($p in $paths) {
  if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Recurse -Force; Write-Host "removed $p" }
  else { Write-Host "already gone: $p" }
}
Write-Host "Done. Old addresses such as /overview now redirect to the new screens."
