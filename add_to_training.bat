@echo off
REM ===========================================================================
REM add_to_training.bat: puts measured whales in the training folder
REM ===========================================================================
REM Double-click this file, then choose a folder with measured whales.
REM Photos are copied. Nothing in the folder you choose is changed.
REM ===========================================================================

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Could not find .venv. Open this folder in Positron and set it up first ^(see README.md^).
    pause
    exit /b 1
)

REM The first time only: the library that reads the MorphoMetriX pictures
.venv\Scripts\python -c "import cv2" 2>nul
if errorlevel 1 (
    echo First time: installing opencv-python ...
    .venv\Scripts\python -m pip install opencv-python
    if errorlevel 1 (
        echo.
        echo It could not be installed: see the messages above.
        pause
        exit /b 1
    )
)

.venv\Scripts\python training\add_to_training.py
echo.
pause
