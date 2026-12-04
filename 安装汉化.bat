@echo off
setlocal
if not exist "%~dp0tools\v4_install.ps1" (
    echo Extract the entire archive to a folder first.
    pause
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\v4_install.ps1" %*
set "SUZERAIN_INSTALL_RESULT=%ERRORLEVEL%"
pause
exit /b %SUZERAIN_INSTALL_RESULT%
