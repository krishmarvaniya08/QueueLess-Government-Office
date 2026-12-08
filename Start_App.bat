@echo off
title QueueLess Government Office - Launcher
color 0A
cls

echo =====================================================================
echo           QUEUELESS GOVERNMENT OFFICE - STARTUP LAUNCHER
echo =====================================================================
echo.

cd /d "%~dp0"

echo [1/3] Checking MySQL Service...
tasklist /FI "IMAGENAME eq mysqld.exe" 2>NUL | find /I /N "mysqld.exe">NUL
if "%ERRORLEVEL%"=="0" (
    echo [OK] MySQL is already running.
) else (
    echo [*] Starting MySQL server from XAMPP...
    if exist "C:\xampp\mysql\bin\mysqld.exe" (
        start "" "C:\xampp\mysql\bin\mysqld.exe" --defaults-file="C:\xampp\mysql\bin\my.ini" --standalone
        timeout /t 3 /nobreak >nul
        echo [OK] MySQL server started.
    ) else (
        echo [!] C:\xampp\mysql\bin\mysqld.exe not found!
        echo     Please make sure XAMPP MySQL is started.
    )
)

echo.
echo [2/3] Starting Flask Application Backend on Port 8000...
tasklist /FI "IMAGENAME eq python.exe" 2>NUL | find /I /N "python.exe">NUL
if "%ERRORLEVEL%"=="0" (
    echo [*] Restarting any existing Python server instance...
    taskkill /F /IM python.exe >nul 2>&1
    timeout /t 1 /nobreak >nul
)

start "QueueLess Server (Port 8000)" cmd /k "python backend/app.py"

echo [*] Waiting for server to initialize...
timeout /t 4 /nobreak >nul

echo.
echo [3/3] Launching Web Browser...
start http://127.0.0.1:8000

echo.
echo =====================================================================
echo   QueueLess Government Office Application is now RUNNING!
echo =====================================================================
echo.
echo   Local Web URL:  http://127.0.0.1:8000
echo   Citizen Login:  citizen@example.com   / Citizen@123
echo   Officer Login:  officer@example.com   / Officer@123
echo   Admin Login:    admin@example.com     / Admin@123
echo   TV Display:     http://127.0.0.1:8000/tv-display.html
echo.
echo   (To stop the application, simply close the QueueLess Server window)
echo =====================================================================
pause
