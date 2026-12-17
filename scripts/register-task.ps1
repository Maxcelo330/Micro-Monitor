$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Ejecute primero scripts/install.ps1' }
$action = New-ScheduledTaskAction -Execute $python -Argument '-m uvicorn monitor:app --host 127.0.0.1 --port 8765' -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$task = Register-ScheduledTask -TaskName 'MicroMonitor' -Action $action -Trigger $trigger -Description 'Inicia el servicio local Micro Monitor' -Force -PassThru
Write-Host 'Tarea registrada por solicitud explícita:' $task.TaskName
