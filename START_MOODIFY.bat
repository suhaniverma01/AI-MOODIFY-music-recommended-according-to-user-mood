@echo off
setlocal
title MOODIFY
cd /d "%~dp0"
echo.
echo  ==============================
echo    MOODIFY  -  starting...
echo  ==============================
echo.

rem ---- find Python -------------------------------------------------------
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY goto :nopython

rem ---- first-time setup (only once) --------------------------------------
if exist "venv\Scripts\python.exe" goto :haveenv
echo First-time setup: creating environment ... (1-2 minutes)
%PY% -m venv venv
if errorlevel 1 goto :fail
:haveenv

if exist "venv\.installed" goto :havepackages
echo Installing packages ... (3-6 minutes, needs internet, only the first time)
"venv\Scripts\python.exe" -m pip install --upgrade pip
"venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :fail
echo done> "venv\.installed"
:havepackages

if not exist ".env" if exist ".env.example" copy ".env.example" ".env" >nul

echo Preparing database ...
"venv\Scripts\python.exe" manage.py migrate --noinput
if errorlevel 1 goto :fail
"venv\Scripts\python.exe" manage.py ensure_demo_user

echo.
echo  MOODIFY is running at  http://127.0.0.1:8000/
echo  Login:  username  demo    password  demo1234
echo  (Keep this window open. Close it to stop the app.)
echo.
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8000/"
"venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000
goto :end

:nopython
echo  Python is not installed.
echo  1. Download it from https://www.python.org/downloads/
echo  2. During install TICK the box "Add python.exe to PATH"
echo  3. Double-click START_MOODIFY.bat again
goto :end

:fail
echo.
echo  Something went wrong (see the message above).
echo  Make sure you are connected to the internet and try again.

:end
echo.
pause
