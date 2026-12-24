@echo off
setlocal
echo AutoMe    ^|    Desktop suggestion preview
echo.
python -I -B "%~dp0plugins\autome\companion.py"
echo.
echo Preview only. Nothing was typed or sent.
if /i not "%~1"=="--once" pause
