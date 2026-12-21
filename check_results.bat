@echo off
REM ===========================================================================
REM check_results.bat: the two checks, from your hand measurements in
REM D:\whale_morphology\model_performance\manual_measurements
REM ===========================================================================
REM   Morphometrix_comparison\morphometrix_vs_app_summary.txt   the app against MorphoMetriX
REM   model_performance\summary_humpback_N.txt   the newest model against you
REM Run it as often as you like. Your measurements are never changed.
REM ===========================================================================

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Could not find .venv. Open this folder in Positron and set it up first ^(see README.md^).
    pause
    exit /b 1
)

.venv\Scripts\python training\check_results.py
echo.
pause
