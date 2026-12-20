@echo off
rem Starts the Python version of AKBV in your browser.
rem The first time, it also installs what it needs (Flask and pypdf).
title AKBV
cd /d "%~dp0"

rem Find Python 3: the "py" launcher first, then "python".
set "PY="
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY goto have_python
python -c "import sys; sys.exit(sys.version_info[0] != 3)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto have_python

echo.
echo Python 3 was not found.
echo Install it from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" on the first screen, then run this again.
echo.
pause
exit /b 1

:have_python
%PY% -c "import flask, pypdf" >nul 2>nul
if not errorlevel 1 goto start
echo Installing what AKBV needs. This only happens the first time...
%PY% -m pip install -r requirements.txt
if not errorlevel 1 goto start
echo.
echo The install did not work. The messages above say why.
echo.
pause
exit /b 1

:start
echo.
echo Starting AKBV. Your browser will open http://127.0.0.1:8765
echo Close this window to stop AKBV.
echo.
%PY% -m akbv
echo.
echo AKBV has stopped.
pause
