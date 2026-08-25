@echo off
REM ===================================================================
REM  Double-click this file in Windows Explorer to run the LA County
REM  scraper. Installs Python if needed, sets up a virtual environment,
REM  installs prerequisites, and writes leads_la_county.csv next to it.
REM ===================================================================

REM Work from the folder this .bat lives in.
cd /d "%~dp0"

set "VENV_DIR=.venv"

REM --- Find a Python interpreter ---
call :find_python
if defined PY goto :have_python

REM --- Not found: auto-install Python via winget (Windows 10 1709+/11) ---
where winget >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3 was not found and winget is unavailable to install it.
    echo Install Python from https://www.python.org/downloads/ and tick
    echo "Add Python to PATH" during setup, then re-run this file.
    echo.
    pause
    exit /b 1
)

echo [setup] Python 3 not found. Installing it now ^(one-time^)...
echo        A User Account Control prompt may appear - click Yes.
winget install --id Python.Python.3.12 -e --source winget ^
    --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto :error

REM winget doesn't refresh PATH in this window, so locate python directly.
call :find_python
if defined PY goto :have_python
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%D\python.exe" set "PY=%%D\python.exe"
)
if not defined PY for /d %%D in ("%ProgramFiles%\Python3*") do (
    if exist "%%D\python.exe" set "PY=%%D\python.exe"
)
if not defined PY (
    echo Python was installed, but this window can't see it yet.
    echo Please CLOSE this window and double-click the file again.
    echo.
    pause
    exit /b 1
)

:have_python

REM --- Create the virtual environment if it doesn't exist yet ---
if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo [setup] Creating virtual environment in .venv ...
    "%PY%" %PYARGS% -m venv "%VENV_DIR%"
    if errorlevel 1 goto :error
)

REM --- Use the venv's python directly (no activate needed) ---
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"

REM --- Install/upgrade prerequisites ---
echo [setup] Installing prerequisites (pandas, requests, pyyaml) ...
"%VENV_PY%" -m pip install --quiet --upgrade pip
"%VENV_PY%" -m pip install --quiet pandas requests pyyaml
if errorlevel 1 goto :error

REM --- Run the scraper ---
echo [run] Starting scraper.py ...
echo.
"%VENV_PY%" scraper.py --source la_county
if errorlevel 1 goto :error

echo.
echo Done. Leads written to: %~dp0leads_la_county.csv
echo.
pause
exit /b 0

:find_python
set "PY="
set "PYARGS="
where py >nul 2>&1 && ( set "PY=py" & set "PYARGS=-3" & goto :eof )
where python >nul 2>&1 && ( set "PY=python" & goto :eof )
goto :eof

:error
echo.
echo Something went wrong. See the messages above.
echo.
pause
exit /b 1
