param([switch]$Check,[int]$Port=8765,[string]$DataDirectory=$env:PLYTRACE_DATA)
$ErrorActionPreference='Stop'
if ($Port -lt 1024 -or $Port -gt 65535) { throw "Choose a port from 1024 to 65535." }
if ($DataDirectory) { $DataDirectory=[IO.Path]::GetFullPath($DataDirectory) }
Push-Location $PSScriptRoot
$previousPort=$env:PLYTRACE_PORT
$previousData=$env:PLYTRACE_DATA
try {
  if (!(Test-Path .venv\Scripts\python.exe) -or !(Test-Path frontend\dist\studio\index.html)) {throw "Run setup.ps1 first."}
  $env:PLYTRACE_PORT="$Port"
  if ($DataDirectory) { $env:PLYTRACE_DATA=$DataDirectory }
  Write-Host "Plytrace at http://127.0.0.1:$Port/ after startup. Press Ctrl+C here to stop."
  if ($Check) { & .venv\Scripts\python.exe -m scripts.check_start } else { & .venv\Scripts\python.exe -m backend }
  if ($LASTEXITCODE -ne 0) {throw "Startup failed. Check the log above for a port conflict or another instance using this data folder."}
} finally { $env:PLYTRACE_PORT=$previousPort; $env:PLYTRACE_DATA=$previousData; Pop-Location }
