$ErrorActionPreference='Stop'
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
  $installed = Get-ChildItem "$HOME\AppData\Local\Author Software\nvm\installs" -Directory -Filter 'v24.*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
  if ($installed) { $env:Path = "$($installed.FullName);$env:Path" }
}
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw "Install Node.js 24 with npm and retry." }
function Invoke-PlytraceStep {
  param([string]$Program,[Parameter(ValueFromRemainingArguments=$true)] [string[]]$Arguments)
  & $Program @Arguments
  if ($LASTEXITCODE -ne 0) { throw "$Program exited with code $LASTEXITCODE" }
}
