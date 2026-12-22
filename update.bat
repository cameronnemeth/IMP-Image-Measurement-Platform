@echo off
REM ===========================================================================
REM update.bat: installs the libraries the app needs. Run it when the
REM changelog says so. Close the app first.
REM ===========================================================================

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Could not find .venv. Open this folder in Positron and set it up first ^(see README.md^).
    pause
    exit /b 1
)

.venv\Scripts\python -m pip uninstall -y whale_morphology >nul 2>&1
.venv\Scripts\python -m pip install -e .
if errorlevel 1 (
    echo.
    echo Something went wrong: see the messages above.
) else (
    echo.
    echo Done. You can open the app again.
)
pause
