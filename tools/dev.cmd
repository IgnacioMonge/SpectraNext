@echo off
setlocal EnableDelayedExpansion
where python >nul 2>nul
if not errorlevel 1 (
    python -c "import sys; raise SystemExit(sys.version_info < (3, 9))" >nul 2>nul
    if not errorlevel 1 (
        python "%~dp0dev.py" %*
        exit /b !errorlevel!
    )
)
where py >nul 2>nul
if not errorlevel 1 (
    py -3 "%~dp0dev.py" %*
    exit /b !errorlevel!
)
echo Python 3.9 or newer was not found. 1>&2
exit /b 1
