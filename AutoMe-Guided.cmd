@echo off
setlocal
pushd "%~dp0"
powershell.exe -NoProfile -File ".\guided\start.ps1" -Interactive
popd
pause
