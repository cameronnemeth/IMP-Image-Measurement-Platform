@echo off
REM ===========================================================================
REM make_checks.bat: sets up the folders model_performance and
REM Morphometrix_comparison in D:\whale_morphology
REM ===========================================================================
REM Double-click this file once. Photos are copied. Nothing else is changed.
REM ===========================================================================

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Could not find .venv. Open this folder in Positron and set it up first ^(see README.md^).
    pause
    exit /b 1
)

.venv\Scripts\python training\make_checks.py
echo.
pause
