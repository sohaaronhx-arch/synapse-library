@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
py -3 -c "import sys,sqlite3; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 (
  py -3 -X utf8 "Terminal.py"
  goto finish
)
python -c "import sys,sqlite3; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 (
  echo Python 3.10+ with SQLite is required. Python 3.12 is recommended.
  pause
  exit /b 1
)
python -X utf8 "Terminal.py"
:finish
if errorlevel 1 pause
endlocal
