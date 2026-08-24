@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "CG2L_VENV=%~dp0.venv"
set "CG2L_PY=%CG2L_VENV%\Scripts\python.exe"

if not exist "%CG2L_PY%" (
    echo [chatgpt2latex] First run: creating a private Python environment...
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -m venv "%CG2L_VENV%"
    ) else (
        where python >nul 2>nul
        if errorlevel 1 goto :no_python
        python -m venv "%CG2L_VENV%"
    )
    if errorlevel 1 goto :venv_failed
)

"%CG2L_PY%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 goto :python_too_old

rem Importing the CLI exercises the runtime dependencies as well. If the
rem editable install is missing or a newly-added dependency is absent, repair it.
"%CG2L_PY%" -c "import chatgpt2latex.cli" >nul 2>nul
if errorlevel 1 (
    echo [chatgpt2latex] First run: installing Python dependencies...
    "%CG2L_PY%" -m pip install --disable-pip-version-check -e "%~dp0"
    if errorlevel 1 goto :install_failed
)

if "%~1"=="" goto :interactive

"%CG2L_PY%" -m chatgpt2latex %*
exit /b %errorlevel%

:interactive
echo.
set /p "CG2L_URL=Paste a public ChatGPT share URL: "
if not defined CG2L_URL exit /b 1
echo.
"%CG2L_PY%" -m chatgpt2latex "%CG2L_URL%"
set "CG2L_EXIT=%errorlevel%"
echo.
pause
exit /b %CG2L_EXIT%

:no_python
echo.
echo ERROR: Python 3.10 or newer was not found.
echo Install Python from https://www.python.org/downloads/windows/
echo and enable "Add python.exe to PATH", then run this file again.
exit /b 1

:python_too_old
echo.
echo ERROR: chatgpt2latex requires Python 3.10 or newer.
echo Install a newer Python release, delete the .venv folder, and run again.
exit /b 1

:venv_failed
echo.
echo ERROR: Could not create .venv.
exit /b 1

:install_failed
echo.
echo ERROR: Could not install chatgpt2latex into its private environment.
echo Check your internet connection and the error messages above.
exit /b 1
