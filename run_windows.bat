@echo off
setlocal
title SpotiFan

net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [UYARI] Gercek laptop fan kontrolu icin Yonetici yetkisi gerekir.
    echo         Lutfen bu dosyaya sag tiklayip "Yonetici olarak calistir" deyin.
    echo.
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Sanal ortam olusturuluyor...
    python -m venv .venv
    if errorlevel 1 (
        echo [HATA] Python 3.10+ bulunamadi.
        pause
        exit /b 1
    )
)

echo [2/3] Bagimliliklar kuruluyor...
.venv\Scripts\python.exe -m pip install -q --upgrade pip
.venv\Scripts\python.exe -m pip install -q -r requirements.txt

if not exist "libs\LibreHardwareMonitorLib.dll" (
    echo [3/3] LibreHardwareMonitorLib.dll indiriliyor...
    .venv\Scripts\python.exe scripts\download_lhm.py
)

.venv\Scripts\python.exe -m spotifan
pause
