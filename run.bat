@echo off
title Sabha Pramaan server
cd /d "%~dp0"
echo.
echo ===== Sabha Pramaan =====
echo.

REM ---- find Python (the "py" launcher or "python")
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY ( where python >nul 2>nul && set PY=python )
if not defined PY (
  echo [PROBLEM] Python is not installed, or not on PATH.
  echo Install it from https://www.python.org/downloads/
  echo During setup TICK "Add python.exe to PATH", then double-click run.bat again.
  echo.
  pause
  exit /b 1
)
%PY% --version
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
  echo [PROBLEM] Python 3.10 or newer is needed. Install the latest from python.org.
  pause
  exit /b 1
)

REM ---- check the folder is complete
if not exist "backend\main.py" (
  echo [PROBLEM] backend\main.py not found. Unzip the whole zip first, then run run.bat from inside that folder.
  pause
  exit /b 1
)

echo.
echo Installing required packages (first time takes 1-2 minutes)...
%PY% -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
  echo [PROBLEM] Package install failed. Check your internet connection and try again.
  pause
  exit /b 1
)

echo.
echo Starting... the browser will open at http://localhost:8000
echo If Windows Firewall asks, click "Allow access".
echo KEEP THIS WINDOW OPEN while you use the site. Close it to stop.
echo.
start "" cmd /c "timeout /t 6 /nobreak >nul && start http://localhost:8000"
cd backend
%PY% -m uvicorn main:app --host 0.0.0.0 --port 8000 --proxy-headers
echo.
echo [STOPPED] The server stopped. If you see "address already in use" above,
echo another program is using port 8000 - close it or restart the computer.
pause
