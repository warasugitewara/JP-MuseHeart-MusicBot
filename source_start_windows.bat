@echo off
set errorlevel=0

set python_cmd=py -3

python3 --version >nul 2>nul
if not errorlevel 1 (
    set python_cmd=python3
)

if not exist venv (
    %python_cmd% -m venv venv
    call "venv\Scripts\activate"
    pip install -r requirements.txt
) else (
    call "venv\Scripts\activate"
)

rem The bot exits with code 75 when it requests a restart (e.g. Discord rate limit).
rem Keep in sync with RESTART_EXIT_CODE in utils/others.py.
:start
python main.py
if errorlevel 75 if not errorlevel 76 (
    echo The bot requested a restart. Restarting in 120 seconds...
    timeout /t 120
    goto start
)
pause
