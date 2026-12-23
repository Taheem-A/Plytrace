$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
 . .\scripts\node.ps1
 Invoke-PlytraceStep .venv\Scripts\ruff.exe check backend tests scripts
 Invoke-PlytraceStep .venv\Scripts\mypy.exe backend
 Invoke-PlytraceStep .venv\Scripts\python.exe -m pytest -q
 Invoke-PlytraceStep npm.cmd --prefix frontend run lint
 Invoke-PlytraceStep npm.cmd --prefix frontend test
 Invoke-PlytraceStep npm.cmd --prefix frontend run build
 Invoke-PlytraceStep .venv\Scripts\python.exe -m tests.e2e.walk
} finally { Pop-Location }
