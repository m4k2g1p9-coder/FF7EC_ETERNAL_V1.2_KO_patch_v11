@echo off
setlocal
cd /d "%~dp0"
rem FF7EC Korean patch - black screen diagnosis. Read only: changes nothing in the game, hosts file or settings.
rem ASCII only and CRLF on purpose (cmd.exe misreads UTF-8 batch files). The messages come from ff7ko_diag.ps1.
rem Best run while the black screen is showing (game and server still running). Optional: Diagnose.bat -GameDir "D:\Games\FF7EC"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ff7ko_diag.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
