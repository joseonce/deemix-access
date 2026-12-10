@echo off
title Subiendo DeemixAccess a GitHub - joseonce/deemix-access
cd /d "%~dp0"

echo ========================================================
echo   Subiendo DeemixAccess a GitHub
echo   Repositorio: https://github.com/joseonce/deemix-access
echo ========================================================
echo.

git push -u origin main

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================================
    echo   [EXITO] Proyecto subido correctamente a GitHub!
    echo   https://github.com/joseonce/deemix-access
    echo ========================================================
) else (
    echo.
    echo [ERROR] Hubo un problema al subir a GitHub.
)

echo.
pause
