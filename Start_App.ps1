# =====================================================================
#        QueueLess Government Office - One-Click PowerShell Launcher
# =====================================================================

$ProjectRoot = $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=====================================================================" -ForegroundColor Cyan
Write-Host "       QUEUELESS GOVERNMENT OFFICE - STARTUP LAUNCHER               " -ForegroundColor Yellow
Write-Host "=====================================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Check & Start MySQL
Write-Host "[1/3] Checking MySQL Service..." -ForegroundColor White
$mysqlProc = Get-Process mysqld -ErrorAction SilentlyContinue
if ($mysqlProc) {
    Write-Host "[OK] MySQL is already running." -ForegroundColor Green
} else {
    Write-Host "[*] Starting MySQL Server from XAMPP..." -ForegroundColor Yellow
    if (Test-Path "C:\xampp\mysql\bin\mysqld.exe") {
        Start-Process "C:\xampp\mysql\bin\mysqld.exe" -ArgumentList "--defaults-file=C:\xampp\mysql\bin\my.ini", "--standalone" -WindowStyle Hidden
        Start-Sleep -Seconds 3
        Write-Host "[OK] MySQL started successfully." -ForegroundColor Green
    } else {
        Write-Host "[!] Warning: XAMPP MySQL binary not found at C:\xampp\mysql\bin\mysqld.exe" -ForegroundColor Red
        Write-Host "    Please ensure MySQL service is running." -ForegroundColor Red
    }
}

Write-Host ""

# 2. Check & Start Python Flask Server
Write-Host "[2/3] Starting Flask Application Backend on Port 8000..." -ForegroundColor White
Get-Process python -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 1

Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$ProjectRoot'; python backend/app.py"

Write-Host "[*] Waiting for backend to initialize..." -ForegroundColor Yellow
Start-Sleep -Seconds 4

# 3. Open Browser
Write-Host ""
Write-Host "[3/3] Opening QueueLess Portal in Browser..." -ForegroundColor White
Start-Process "http://127.0.0.1:8000"

Write-Host ""
Write-Host "=====================================================================" -ForegroundColor Green
Write-Host "  QueueLess Government Office Application is now RUNNING!            " -ForegroundColor Green
Write-Host "=====================================================================" -ForegroundColor Green
Write-Host ""
Write-Host "  Portal URL:    http://127.0.0.1:8000" -ForegroundColor Cyan
Write-Host "  TV Display:    http://127.0.0.1:8000/tv-display.html" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Credentials:" -ForegroundColor Yellow
Write-Host "    Citizen:  citizen@example.com   / Citizen@123" -ForegroundColor White
Write-Host "    Officer:  officer@example.com   / Officer@123" -ForegroundColor White
Write-Host "    Admin:    admin@example.com     / Admin@123" -ForegroundColor White
Write-Host ""
Write-Host "=====================================================================" -ForegroundColor Cyan
