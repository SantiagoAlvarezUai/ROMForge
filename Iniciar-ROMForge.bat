@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "VENV_DIR=%~dp0.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "VENV_PYW=%VENV_DIR%\Scripts\pythonw.exe"
set "REQ_FILE=%~dp0requirements.txt"
set "MAIN_PY=%~dp0main.py"

REM Detectar Python 3
set "SYS_PY="
where python >nul 2>&1
if %ERRORLEVEL% equ 0 (
    set "SYS_PY=python"
) else (
    where py >nul 2>&1
    if %ERRORLEVEL% equ 0 (
        set "SYS_PY=py -3"
    )
)

REM Crear entorno virtual si no existe
if not exist "%VENV_PY%" (
    if "%SYS_PY%"=="" (
        echo [ERROR] No se encontro Python 3 en el sistema.
        echo Instala Python 3 desde https://www.python.org/downloads/
        pause
        exit /b 1
    )
    echo [ROMForge] Creando entorno virtual...
    %SYS_PY% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [ERROR] No se pudo crear el entorno virtual .venv
        pause
        exit /b 1
    )
)

REM Instalar dependencias si falta pywebview
"%VENV_PY%" -c "import webview" >nul 2>&1
if errorlevel 1 (
    echo [ROMForge] Instalando dependencias desde requirements.txt...
    "%VENV_PY%" -m pip install -r "%REQ_FILE%"
    if errorlevel 1 (
        echo [ERROR] No se pudieron instalar las dependencias. Verifica tu conexion a Internet.
        pause
        exit /b 1
    )
)

REM Si se pasa --smoke-test o --debug, ejecutar en primer plano y devolver codigo de salida
if /i "%~1"=="--smoke-test" (
    "%VENV_PY%" "%MAIN_PY%" %*
    exit /b %ERRORLEVEL%
)
if /i "%~1"=="--debug" (
    "%VENV_PY%" "%MAIN_PY%" %*
    exit /b %ERRORLEVEL%
)

REM Inicio normal sin ventana de consola
if exist "%VENV_PYW%" (
    start "" "%VENV_PYW%" "%MAIN_PY%"
) else (
    start "" "%VENV_PY%" "%MAIN_PY%"
)
exit /b 0
