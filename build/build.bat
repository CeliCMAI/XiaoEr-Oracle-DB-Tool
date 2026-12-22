@echo off
setlocal enabledelayedexpansion

echo ===================================================
echo     XiaoEr Oracle Docker DB Tool v2 - Build Single EXE
echo ===================================================
echo.

cd /d "%~dp0\.."

python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not found in PATH!
    echo Please ensure Python 3.8+ is installed and added to your system PATH.
    pause
    exit /b 1
)

echo [1/4] Installing / verifying requirements...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install requirements.
    pause
    exit /b 1
)

echo.
echo [2/4] Generating logo and icon...
python assets\generate_icon.py
if %errorlevel% neq 0 (
    echo [ERROR] Could not generate the icon.
    pause
    exit /b 1
)

echo.
echo [3/4] Running PyInstaller...
pyinstaller --clean --noconfirm XiaoEr-Oracle-DB-Tool.spec
if %errorlevel% neq 0 (
    echo [ERROR] PyInstaller build failed!
    pause
    exit /b 1
)

echo.
echo [4/4] Copying default config template next to EXE...
if not exist "dist\config" mkdir "dist\config"
copy /y "config\default_config.json" "dist\config\" >nul

echo.
echo [5/5] Building the installer with Inno Setup (if installed)...
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ISCC%" (
    "%ISCC%" installer\XiaoEr-Oracle-DB-Tool.iss
) else (
    echo [SKIP] Inno Setup 6 not found. Install it from https://jrsoftware.org to build the setup.
)

echo.
echo ===================================================
echo  BUILD SUCCESSFUL!
echo  Executable: dist\XiaoEr-Oracle-DB-Tool.exe
echo  Installer:  installer\output\XiaoEr-Oracle-DB-Tool-Setup-2.0.0.exe
echo ===================================================
echo.
pause
