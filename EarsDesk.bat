@echo off
set "PY=pythonw"
where pythonw >nul 2>nul || set "PY=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
start "" %PY% "%~dp0main.py"
