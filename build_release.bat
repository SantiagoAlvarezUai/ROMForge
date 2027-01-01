@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "VENV_DIR=%~dp0.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "DIST_APP=%~dp0dist\ROMForge"

if not exist "%VENV_PY%" (
    where python >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] No se encontro Python 3 en el sistema.
        exit /b 1
    )
    echo [ROMForge] Creando entorno virtual...
    python -m venv "%VENV_DIR%"
    if errorlevel 1 exit /b 1
)

echo [ROMForge] Verificando dependencias de build...
"%VENV_PY%" -c "import webview" >nul 2>&1
if errorlevel 1 (
    "%VENV_PY%" -m pip install -r "%~dp0requirements.txt"
    if errorlevel 1 exit /b 1
)

"%VENV_PY%" -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    "%VENV_PY%" -m pip install pyinstaller
    if errorlevel 1 exit /b 1
)

echo [ROMForge] Compilando dist\ROMForge\ROMForge.exe...
if not exist "%~dp0ui\icon.ico" (
    echo [AVISO] No se encontro ui\icon.ico; continuando sin icono personalizado.
)
"%VENV_PY%" -m PyInstaller --clean --noconfirm "%~dp0romforge.spec"
if errorlevel 1 (
    echo [ERROR] Fallo la compilacion con PyInstaller.
    exit /b 1
)

REM Asegurar carpeta tools limpia (sin binarios de terceros)
if exist "%DIST_APP%\tools" rmdir /s /q "%DIST_APP%\tools"
mkdir "%DIST_APP%\tools"
if exist "%~dp0tools\.gitkeep" copy /y "%~dp0tools\.gitkeep" "%DIST_APP%\tools\.gitkeep" >nul

if exist "%~dp0README.md" copy /y "%~dp0README.md" "%DIST_APP%\README.md" >nul
if exist "%~dp0LICENSE" copy /y "%~dp0LICENSE" "%DIST_APP%\LICENSE" >nul

echo [ROMForge] Build listo en: %DIST_APP%\ROMForge.exe
exit /b 0
