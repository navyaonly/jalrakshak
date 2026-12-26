@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" start.py
  goto finish
)
py -3.12 -c "import venv" >nul 2>nul
if "%errorlevel%"=="0" (
  py -3.12 start.py
  goto finish
)
py -3.11 -c "import venv" >nul 2>nul
if "%errorlevel%"=="0" (
  py -3.11 start.py
  goto finish
)
python -c "import sys, venv; sys.exit(int(sys.version_info < (3, 11)))" >nul 2>nul
if "%errorlevel%"=="0" (
  python start.py
  goto finish
)
py -3 -c "import sys, venv; sys.exit(int(sys.version_info < (3, 11)))" >nul 2>nul
if "%errorlevel%"=="0" (
  py -3 start.py
  goto finish
)
if exist "%USERPROFILE%\anaconda3\envs\jalrakshak\python.exe" (
  "%USERPROFILE%\anaconda3\envs\jalrakshak\python.exe" start.py
  goto finish
)
echo Please install Python 3.12 with the Python launcher, then open Start.bat again.
:finish
pause
endlocal
