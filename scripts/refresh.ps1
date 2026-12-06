# Weekly refresh: re-download the rolling data, rebuild site/data and commit it if it changed. Never pushes.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONIOENCODING = 'utf-8'
uv run python -m posto_check.pipeline --out site/data --refresh
if ($LASTEXITCODE -ne 0) { throw "pipeline failed ($LASTEXITCODE)" }
git add site/data
if ($LASTEXITCODE -ne 0) { throw "git add failed ($LASTEXITCODE)" }
# meta.json changes on every run (generated_at), so ignore it when deciding whether data changed
git diff --cached --quiet -- site/data ':!site/data/meta.json'
if ($LASTEXITCODE -ne 0) {
    git commit -m "data: weekly refresh $(Get-Date -Format 'yyyy-MM-dd')" -m "Generated with AI`n`nCo-Authored-By: AI <ai@example.com>" -- site/data
    if ($LASTEXITCODE -ne 0) { throw "git commit failed ($LASTEXITCODE)" }
    Write-Host "Committed. Review, then push yourself: git push"
} else {
    git reset -q -- site/data
    git checkout -- site/data/meta.json
    Write-Host "nothing to commit (only meta.json changed or no changes)."
}
