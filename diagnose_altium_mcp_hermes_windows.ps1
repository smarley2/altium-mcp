<#
Diagnose why Hermes does not expose the Altium MCP tools on Windows.
Run in PowerShell on the Windows/Altium machine, then paste the output back to Hermes.

Usage:
  powershell -ExecutionPolicy Bypass -File .\diagnose_altium_mcp_hermes_windows.ps1
#>
param(
    [string]$ServerName = "altium"
)

$ErrorActionPreference = "Continue"

function Section($name) { Write-Host "`n===== $name =====" -ForegroundColor Cyan }
function Run($cmd) {
    Write-Host "> $cmd" -ForegroundColor DarkGray
    try { Invoke-Expression $cmd } catch { Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red }
}

Section "Basic commands"
Run "where.exe hermes"
Run "hermes --version"
Run "where.exe python"
Run "python --version"
Run "where.exe py"
Run "py -0p"

Section "Hermes profile/config paths"
Run "hermes profile list"
Run "hermes config path"
Run "hermes config env-path"
Run "hermes status --all"

Section "MCP registration"
Run "hermes mcp list"
Run "hermes mcp test $ServerName"

Section "MCP-related config excerpt"
$configPath = (& hermes config path 2>$null | Select-Object -Last 1).Trim()
Write-Host "configPath=$configPath"
if ($configPath -and (Test-Path $configPath)) {
    $lines = Get-Content $configPath
    $start = ($lines | Select-String -Pattern '^mcp_servers:' | Select-Object -First 1).LineNumber
    if ($start) {
        $from = [Math]::Max(1, $start)
        $to = [Math]::Min($lines.Count, $start + 30)
        for ($i=$from; $i -le $to; $i++) { "{0,4}: {1}" -f $i, $lines[$i-1] }
    } else {
        Write-Host "No mcp_servers section found."
    }
} else {
    Write-Host "Config path not found/readable."
}

Section "Altium MCP repo checks"
$Candidates = @(
    (Get-Location).Path,
    "$env:USERPROFILE\Documents\github\altium-mcp",
    "$env:USERPROFILE\Documents\altium-mcp",
    "C:\github\altium-mcp"
) | Select-Object -Unique
foreach ($p in $Candidates) {
    if (Test-Path (Join-Path $p "start_server.py")) {
        Write-Host "Repo candidate: $p" -ForegroundColor Green
        Push-Location $p
        Run "git status --short --branch"
        Run "git log -1 --oneline"
        Run "Test-Path .\start_server.py"
        Run "Test-Path .\server\main.py"
        Run "Test-Path .\server\AltiumScript\Altium_API.PrjScr"
        Run "Test-Path .\server\.venv\Scripts\python.exe"
        if (Test-Path ".\server\.venv\Scripts\python.exe") {
            Run ".\server\.venv\Scripts\python.exe -c \"import mcp, PIL, win32gui; print('imports ok')\""
        }
        Pop-Location
    }
}

Section "Recent MCP/gateway logs"
$home = Join-Path $env:USERPROFILE ".hermes"
$logs = @(
    (Join-Path $home "logs\mcp-stderr.log"),
    (Join-Path $home "logs\agent.log"),
    (Join-Path $home "logs\errors.log"),
    (Join-Path $home "logs\gateway.log")
)
foreach ($log in $logs) {
    Write-Host "--- $log ---" -ForegroundColor Yellow
    if (Test-Path $log) { Get-Content $log -Tail 80 } else { Write-Host "not found" }
}

Section "Recommended next command if registration is missing"
Write-Host "If hermes mcp list did not show '$ServerName', run:"
Write-Host "  cd <path-to-altium-mcp>"
Write-Host "  hermes mcp add $ServerName --command python --args <full-path-to-altium-mcp>\start_server.py"
Write-Host "Then restart Hermes or run /reload-mcp in the active session."
