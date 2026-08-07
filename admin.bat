@echo off
setlocal
color 0A
title FinSight AI Admin Console

echo ===================================================
echo               FINSIGHT AI ADMIN CONSOLE            
echo ===================================================
echo.

python "%~dp0admin.py" %*

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Admin command exited with code %errorlevel%
    exit /b %errorlevel%
)

endlocal
