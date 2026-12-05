<#
.SYNOPSIS
  Runs the paper runs listed in run_queue.yaml (Cells 8, 9, 9b), one method at a time, until the dollar cap (15.80 USD in
  shared_config.yaml, OpenRouter key spend) is reached. Safe to start again every day: finished work is skipped.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\run_queue.ps1 -DryRun     # show the plan, no API calls
  powershell -ExecutionPolicy Bypass -File .\run_queue.ps1             # run
  powershell -ExecutionPolicy Bypass -File .\run_queue.ps1 -Only baseline   # only items starting with this id
#>
param(
    [switch]$DryRun,
    [switch]$List,          # like -DryRun, and also prints every single item
    [string]$Only = "",
    [int]$MaxItems = 0
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$py = Join-Path $root 'envs\jupyter\.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "launcher environment not found: $py (run envs\setup_envs.ps1 -Only jupyter)" }
$env:PYTHONPATH = $root
$env:PYTHONIOENCODING = 'utf-8'
$env:UV_SYSTEM_CERTS = '1'

function Test-Proxy { try { $null = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/healthz' -TimeoutSec 3; $true } catch { $false } }

# keys: only report "set" / "missing" (the proxy and the notebooks read .env themselves)
$keyStatus = & $py -c "from load_secrets import load_secrets; import os; load_secrets(verbose=False); print('OPENROUTER_API_KEY', 'set' if os.environ.get('OPENROUTER_API_KEY') else 'missing')"
Write-Host $keyStatus
if ($keyStatus -match 'missing' -and -not $DryRun) { throw "OPENROUTER_API_KEY is missing: fill .env first (see HOW_TO_RUN.md)" }

if ($List) { $DryRun = $true }
$startedProxy = $null
if (-not $DryRun -and -not (Test-Proxy)) {
    New-Item -ItemType Directory -Force (Join-Path $root 'results\raw') | Out-Null
    $startedProxy = Start-Process -FilePath $py -ArgumentList '-m', 'common.llm_proxy' -WorkingDirectory $root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $root 'results\raw\llm_proxy.out.log') -RedirectStandardError (Join-Path $root 'results\raw\llm_proxy.err.log')
    $ok = $false
    foreach ($i in 1..30) { Start-Sleep -Milliseconds 700; if (Test-Proxy) { $ok = $true; break } }
    if (-not $ok) { throw "the proxy did not start; see results\raw\llm_proxy.err.log" }
    Write-Host "Proxy started (separate background process, pid $($startedProxy.Id))."
} elseif (-not $DryRun) {
    Write-Host "Proxy already running - using it."
}

$queueArgs = @('-m', 'common.run_queue')
if ($DryRun) { $queueArgs += '--dry-run' }
if ($List) { $queueArgs += '--list' }
if ($Only) { $queueArgs += @('--only', $Only) }
if ($MaxItems -gt 0) { $queueArgs += @('--max-items', $MaxItems) }
$code = 0
try {
    & $py @queueArgs
    $code = $LASTEXITCODE
}
finally {
    if ($startedProxy -and -not $startedProxy.HasExited) {
        & taskkill.exe /PID $startedProxy.Id /T /F | Out-Null   # the launcher and its python child
        Write-Host "Proxy stopped (it was started by this script)."
    }
}
exit $code
