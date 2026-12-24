@echo off
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -File "%~dp0relay\preview.ps1"
if errorlevel 1 echo The relay did not finish. See relay\README.md for setup.
pause
