@echo off
REM ===========================================================================
REM train.bat: trains the model on this computer's graphics card
REM ===========================================================================
REM The first time, this also downloads PyTorch (a few GB) into
REM D:\whale_morphology\training_python, apart from the app.
REM Results go to D:\whale_morphology\models. Keep the laptop plugged in.
REM ===========================================================================

cd /d "%~dp0"
set TOOLS=D:\whale_morphology\training_python
set PY=%TOOLS%\Scripts\python.exe
set TORCH_HOME=%TOOLS%\start

"%PY%" -c "import torch, torchvision, cv2, onnx" 2>nul
if not errorlevel 1 goto ready
REM Set up before 0.9.0: only the library for the app's files is missing
"%PY%" -c "import torch, torchvision, cv2" 2>nul
if not errorlevel 1 (
    "%PY%" -m pip install onnx
    goto ready
)

if not exist ".venv\Scripts\python.exe" (
    echo Could not find .venv. Open this folder in Positron and set it up first ^(see README.md^).
    goto end
)
echo First time: setting up PyTorch. This can take a while ...
.venv\Scripts\python -m venv --clear "%TOOLS%"
if errorlevel 1 goto failed
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu130
if errorlevel 1 goto failed
"%PY%" -m pip install opencv-python numpy onnx
if errorlevel 1 goto failed

:ready
"%PY%" -c "import torch, sys; ok = torch.cuda.is_available(); print('Graphics card:', torch.cuda.get_device_name() if ok else 'NOT FOUND'); sys.exit(not ok)"
if errorlevel 1 (
    echo PyTorch can't use the graphics card, so training would take far too long.
    goto end
)

echo.
echo   1  Practice run: tests on January 30, and leaves the real test day alone
echo   2  New version:  tests on the real test whales, and saves humpback_1, _2, ...
echo.
choice /c 12 /n /m "Press 1 or 2: "
if errorlevel 2 (
    "%PY%" training\train_body_condition.py
) else (
    "%PY%" training\train_body_condition.py --hold 20260130
)
goto end

:failed
echo.
echo PyTorch could not be set up: see the messages above.

:end
echo.
pause
