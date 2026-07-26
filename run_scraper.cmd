@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment not found: .venv\Scripts\python.exe
  echo Create it first with: py -m venv .venv
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "scrape_service_problem_dropdowns.py" %*
set "exit_code=%errorlevel%"
if not "%exit_code%"=="0" pause
exit /b %exit_code%
