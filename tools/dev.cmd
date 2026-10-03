@echo off
rem No delayed expansion: arguments containing "!" must reach dev.py intact.
where python >nul 2>nul
if errorlevel 1 goto try_py
python -c "import sys; raise SystemExit(sys.version_info < (3, 9))" >nul 2>nul
if errorlevel 1 goto try_py
python "%~dp0dev.py" %*
exit /b %errorlevel%
:try_py
where py >nul 2>nul
if errorlevel 1 goto missing
py -3 "%~dp0dev.py" %*
exit /b %errorlevel%
:missing
echo Python 3.9 or newer was not found. 1>&2
exit /b 1
