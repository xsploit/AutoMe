@echo off
setlocal
pushd "%~dp0" || exit /b 1
node start.mjs
set "result=%errorlevel%"
popd
pause
exit /b %result%
