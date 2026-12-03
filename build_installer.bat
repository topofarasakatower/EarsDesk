@echo off
rem Compile the EarsDesk installer. Run build.bat first.
cd /d "%~dp0"

if not exist "dist\EarsDesk\EarsDesk.exe" (
  echo Build the app first: build.bat
  exit /b 1
)

set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo Inno Setup 6 not found. Install it with:
  echo   winget install --id JRSoftware.InnoSetup -e
  exit /b 1
)

"%ISCC%" installer\EarsDesk.iss
if errorlevel 1 exit /b 1

echo.
echo Installer: installer\EarsDesk-Setup-1.0.0.exe
