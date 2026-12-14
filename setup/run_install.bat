@echo off
setlocal
cd /d "%~dp0.."
rem FF7EC ETERNAL V1.2 Korean patch - installer.
rem ASCII only and CRLF on purpose: cmd.exe misreads UTF-8 batch files on Korean Windows. Korean help: the .txt files.
rem Exit code: the installer's own (0 = installed, 3 = installed in part, 2 = a part got no file, 1 = stopped).

rem The modules the patch really loads; a Python counts only if all of them load in it.
set "DEEP=import UnityPy, lz4.block; from cryptography.hazmat.primitives.ciphers import Cipher; from cryptography.hazmat.primitives.padding import PKCS7"
set "PY="
set "TRIED="
for %%V in (3.13 3.12 3.11 3.10 3.14) do if not defined PY call :try "py -%%V"
if not defined PY call :try "py -3"
if not defined PY call :try "python"
if not defined PY goto nopython

echo Python: %PY%
echo Applying the Korean patch. Close the game and the server first.
%PY% -X utf8 ff7ko_install.py install %*
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" echo Done: the Korean patch is installed.
if "%RC%"=="3" echo Installed in part: some files could not be patched on this PC. Read the messages above.
if not "%RC%"=="0" if not "%RC%"=="3" echo FAILED with exit code %RC%. Read the messages above.
pause
exit /b %RC%

:try
rem %1 = a Python command. Used only if it is Python 3.10 - 3.14 and the patch's modules load in it.
set "C=%~1"
%C% -c "import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 14) else 1)" >nul 2>nul || exit /b 0
set "TRIED=%TRIED% [%C%]"
%C% -c "%DEEP%" >nul 2>nul && goto tryok
echo Installing the packages the patch needs for %C%: UnityPy, cryptography, lz4 ...
%C% -m pip install --user --disable-pip-version-check -q UnityPy cryptography lz4
%C% -c "%DEEP%" >nul 2>nul && goto tryok
echo   The packages do not load in %C%. Trying another Python if there is one.
exit /b 0
:tryok
set "PY=%C%"
exit /b 0

:nopython
echo.
if defined TRIED echo No Python could load the patch's packages. Tried:%TRIED%
if not defined TRIED echo Python 3.10 - 3.14 was not found.
echo Install Python 3.12, then run Install.bat again:
echo  - python.org installer: https://www.python.org/downloads/
echo  - Python install manager: open a command prompt and run:  py install 3.12
pause
exit /b 1
