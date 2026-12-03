@echo off
rem Build EarsDesk.exe and install it into %LOCALAPPDATA%\Programs\EarsDesk.
cd /d "%~dp0"

python -m PyInstaller --noconfirm --clean --windowed ^
  --name EarsDesk ^
  --icon assets\earsdesk.ico ^
  --add-data "assets;assets" ^
  --add-data "presets;presets" ^
  --collect-all soundcard ^
  --collect-all pycaw ^
  --hidden-import comtypes.stream ^
  --version-file tools\version_info.txt ^
  main.py
if errorlevel 1 exit /b 1

set "DEST=%LOCALAPPDATA%\Programs\EarsDesk"
if exist "%DEST%" rmdir /S /Q "%DEST%"
if not exist "%DEST%" mkdir "%DEST%"
xcopy /E /I /Y "dist\EarsDesk\*" "%DEST%" >nul
echo.
echo Built and installed: %DEST%\EarsDesk.exe
