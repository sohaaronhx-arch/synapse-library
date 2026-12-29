@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "APP=Synapse.pyz"
if not exist "%APP%" set "APP=..\Start.py"
py -3 -c "import sys,sqlite3; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 (
  py -3 -B -X utf8 "%APP%"
  goto finish
)
python -c "import sys,sqlite3; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 (
  echo Python 3.10+ with SQLite is required. Python 3.12 is recommended.
  pause
  exit /b 1
)
python -B -X utf8 "%APP%"
:finish
if errorlevel 1 pause
endlocal
