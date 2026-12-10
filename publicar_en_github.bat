@echo off
title Publicar DeemixAccess en GitHub - Fuentes y Release ZIP
cd /d "%~dp0"

echo ========================================================
echo   Publicador Automatico a GitHub (joseonce/deemix-access)
echo ========================================================
echo.

echo [1/4] Compilando ejecutable y creando DeemixAccess.zip...
python build_exe.py
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Fallo build_exe.py
    pause
    exit /b 1
)
python build_package.py
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Fallo build_package.py
    pause
    exit /b 1
)

echo.
echo [2/4] Preparando codigo fuente...
git add -A
git status --short

echo.
set /p MENSAJE="Escribe la descripcion del cambio para el commit (o pulsa Enter para automatico): "
if "%MENSAJE%"=="" set MENSAJE="Actualizacion de version y mejoras"

echo.
echo [3/4] Creando commit y subiendo codigo fuente a GitHub (rama main)...
git commit -m "%MENSAJE%"
git push origin main

echo.
echo [4/4] Creando Release y subiendo DeemixAccess.zip a GitHub Releases...
python publicar_release_github.py

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================================
    echo   [EXITO TOTAL] Fuentes y Release subidos a GitHub!
    echo   Repositorio: https://github.com/joseonce/deemix-access
    echo   Releases:    https://github.com/joseonce/deemix-access/releases
    echo ========================================================
) else (
    echo.
    echo [AVISO] Hubo un problema al subir la Release.
)

echo.
pause
