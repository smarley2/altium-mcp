<#
Installs/registers the local Altium MCP server with Hermes Agent on Windows.
Run from PowerShell on the same Windows machine that has Altium Designer installed.

Usage:
  powershell -ExecutionPolicy Bypass -File .\install_altium_mcp_for_hermes_windows.ps1

Optional:
  powershell -ExecutionPolicy Bypass -File .\install_altium_mcp_for_hermes_windows.ps1 -RepoPath "C:\path\to\altium-mcp" -Name altium
#>
param(
    [string]$RepoPath = (Get-Location).Path,
    [string]$Name = "altium"
)

$ErrorActionPreference = "Stop"

function Require-Command($cmd) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        throw "Required command '$cmd' was not found in PATH."
    }
}

Require-Command python
Require-Command hermes

$StartServer = Join-Path $RepoPath "start_server.py"
$MainPy = Join-Path $RepoPath "server\main.py"
$ScriptProject = Join-Path $RepoPath "server\AltiumScript\Altium_API.PrjScr"

if (-not (Test-Path $StartServer)) { throw "Missing $StartServer" }
if (-not (Test-Path $MainPy)) { throw "Missing $MainPy" }
if (-not (Test-Path $ScriptProject)) { throw "Missing $ScriptProject" }

$pyver = (& python --version) 2>&1
Write-Host "Python: $pyver"

# Force first-launch dependency bootstrap now, so failures are visible during install.
$VenvPython = Join-Path $RepoPath "server\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating server virtual environment..."
    python -m venv (Join-Path $RepoPath "server\.venv")
    $pip = Join-Path $RepoPath "server\.venv\Scripts\pip.exe"
    & $pip install --quiet "mcp[cli]==1.5.0" "pillow>=11.1.0" "pywin32>=310"
}

# If Altium exists in the default install tree, write config to avoid a startup file-picker dialog during MCP test.
$ConfigPath = Join-Path $RepoPath "server\config.json"
$AltiumExe = $null
$AltiumRoot = "C:\Program Files\Altium"
if (Test-Path $AltiumRoot) {
    $AltiumExe = Get-ChildItem $AltiumRoot -Directory -Filter "AD*" |
        Sort-Object Name -Descending |
        ForEach-Object { Join-Path $_.FullName "X2.EXE" } |
        Where-Object { Test-Path $_ } |
        Select-Object -First 1
}

if ($AltiumExe) {
    $cfg = @{ altium_exe_path = $AltiumExe; script_path = $ScriptProject } | ConvertTo-Json -Depth 3
    Set-Content -Path $ConfigPath -Value $cfg -Encoding UTF8
    Write-Host "Altium found: $AltiumExe"
} else {
    Write-Warning "Altium X2.EXE was not found under C:\Program Files\Altium\AD*. The MCP may open a file picker on first run."
}

# Replace existing registration if present.
$existing = hermes mcp list 2>&1 | Out-String
if ($existing -match "\b$([regex]::Escape($Name))\b") {
    hermes mcp remove $Name | Out-Host
}

Write-Host "Registering MCP '$Name' with Hermes..."
hermes mcp add $Name --command python --args $StartServer | Out-Host

Write-Host "Testing MCP '$Name'..."
hermes mcp test $Name | Out-Host

Write-Host "Done. Restart Hermes or use /reload-mcp in an existing session."
