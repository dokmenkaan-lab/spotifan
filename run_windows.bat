@echo off
setlocal
title SpotiFan - Windows Baslatici

echo ============================================
echo   SpotiFan - Fanlarla Spotify Cal
echo ============================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Python sanal ortami olusturuluyor...
    python -m venv .venv
    if errorlevel 1 (
        echo [HATA] Python 3.10+ bulunamadi. Lutfen python.org adresinden kurun.
        pause
        exit /b 1
    )
)

echo [2/3] Bagimliliklar kontrol ediliyor...
.venv\Scripts\python.exe -m pip install --upgrade pip >nul
.venv\Scripts\python.exe -m pip install -r requirements.txt

if not exist "libs\LibreHardwareMonitorLib.dll" (
    echo [3/3] LibreHardwareMonitorLib.dll indiriliyor...
    .venv\Scripts\python.exe scripts\download_lhm.py
)

echo.
echo [BILGI] Gercek fan PWM kontrolu icin bu dosyaya sag tiklayip
echo         "Yonetici olarak calistir" secenegini kullanabilirsiniz.
echo         Yonetici yetkisi yoksa uygulama guvenli Simulasyon Modunda acilir.
echo.
.venv\Scripts\python.exe -m spotifan
pause
