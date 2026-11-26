@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    echo Install 64-bit Python 3 from python.org, then run this file again.
) else (
    py -3 aot2_custom_titan.py
)
pause
