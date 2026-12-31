@echo off
setlocal
title SpotiFan - EXE Derleyici

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Python sanal ortami olusturuluyor...
    python -m venv .venv
    if errorlevel 1 (
        echo [HATA] Python 3.10+ bulunamadi.
        pause
        exit /b 1
    )
)

echo [2/4] Bagimliliklar ve PyInstaller kuruluyor...
.venv\Scripts\python.exe -m pip install -q --upgrade pip
.venv\Scripts\python.exe -m pip install -q -r requirements.txt pyinstaller

echo [3/4] LibreHardwareMonitorLib.dll indiriliyor...
.venv\Scripts\python.exe scripts\download_lhm.py

echo [4/4] SpotiFan.exe derleniyor...
.venv\Scripts\pyinstaller.exe --clean --noconfirm spotifan.spec
if errorlevel 1 (
    echo [HATA] Derleme basarisiz oldu.
    pause
    exit /b 1
)

echo.
echo [OK] Hazir: dist\SpotiFan.exe
pause
