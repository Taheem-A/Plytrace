param([switch]$SkipEngine)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
  . .\scripts\node.ps1
  if (!(Test-Path .venv\Scripts\python.exe)) { Invoke-PlytraceStep python -m venv .venv }
  Invoke-PlytraceStep .venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
  Invoke-PlytraceStep npm.cmd --prefix frontend ci --no-audit --no-fund
  Invoke-PlytraceStep npm.cmd --prefix frontend run build
  if (!$SkipEngine) {
    $engine = '.tools\sf\stockfish\stockfish-windows-x86-64-universal.exe'
    if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw "For non-x64 platforms use -SkipEngine and select a compatible verified binary." }
    if (!(Test-Path -LiteralPath $engine)) {
      $ProgressPreference='SilentlyContinue'
      New-Item -ItemType Directory -Force .tools | Out-Null
      $archive='.tools\stockfish.zip'
      $source='https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-windows-x86-64-universal.zip'
      Invoke-WebRequest -UseBasicParsing -Uri $source -OutFile $archive
      if ((Get-FileHash $archive).Hash -ne '3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7') { throw "Stockfish archive verification failed." }
      Expand-Archive -LiteralPath $archive -DestinationPath .tools\sf -Force
    }
    Invoke-PlytraceStep .venv\Scripts\python.exe -c 'from backend.engine import Engine,Settings; e=Engine(Settings()); print(e.meta); e.close()'
  }
  Write-Host "Ready. Run .\start.ps1"
} finally { Pop-Location }
