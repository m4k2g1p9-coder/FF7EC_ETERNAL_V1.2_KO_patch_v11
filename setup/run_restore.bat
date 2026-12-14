@echo off
setlocal
cd /d "%~dp0.."
rem FF7EC ETERNAL V1.2 Korean patch - restore the original game files.
rem ASCII only and CRLF on purpose: cmd.exe misreads UTF-8 batch files. Restoring needs no extra packages.
rem Exit code: the restorer's own (0 = restored).

set "PY="
for %%V in (3.13 3.12 3.11 3.10 3.14) do if not defined PY call :try "py -%%V"
if not defined PY call :try "py -3"
if not defined PY call :try "python"
if not defined PY goto nopython

echo Restoring the original game files. Close the game and the server first.
%PY% -X utf8 ff7ko_install.py restore %*
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" echo Done: the original game files are back.
if not "%RC%"=="0" echo FAILED with exit code %RC%. Read the messages above.
pause
exit /b %RC%

:try
set "C=%~1"
%C% -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3, 9) else 1)" >nul 2>nul && set "PY=%C%"
exit /b 0

:nopython
echo Python was not found. Install Python 3.12 from https://www.python.org/downloads/ and run Restore.bat again.
pause
exit /b 1
