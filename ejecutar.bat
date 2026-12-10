@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py %*
    goto :fin
)
if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" main.py %*
    goto :fin
)

where python >nul 2>&1
if %errorlevel%==0 (
    python main.py %*
    goto :fin
)

where py >nul 2>&1
if %errorlevel%==0 (
    py -3 main.py %*
    goto :fin
)

echo [ERROR] No se encontro Python en el sistema.
pause
exit /b 1

:fin
if errorlevel 1 (
    echo.
    echo [ERROR] La aplicacion se cerro con un error.
    pause
)
