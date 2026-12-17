$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Ejecute primero ./scripts/install.ps1' }
New-Item -ItemType Directory -Path (Join-Path (Get-Location) 'private') -Force | Out-Null
if (Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue) { throw 'El puerto 8765 ya está en uso.' }
Start-Process -FilePath $python -ArgumentList '-m','uvicorn','monitor:app','--host','127.0.0.1','--port','8765' -WorkingDirectory (Get-Location) -WindowStyle Hidden -RedirectStandardOutput (Join-Path (Get-Location) 'private\service.log') -RedirectStandardError (Join-Path (Get-Location) 'private\service-error.log')
Start-Sleep -Seconds 2
Start-Process 'http://127.0.0.1:8765'
Write-Host 'Micro Monitor iniciado. Para detenerlo use ./scripts/stop.ps1'
