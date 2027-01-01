# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: Tek dosya (onefile), UAC Yonetici izinli SpotiFan.exe derlemesi."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH)
LIBS_DIR = ROOT / "libs"

datas = []
binaries = []
hiddenimports = [
    "spotifan",
    "spotifan.gui.app",
    "spotifan.hardware.windows_lhm",
    "spotifan.hardware.windows_nbfc",
    "spotifan.hardware.windows_nvml",
    "spotifan.hardware.windows_thermal_load",
    "spotifan.hardware.laptop_manager",
    "spotifan.hardware.laptop_info",
    "spotifan.hardware.lhm_downloader",
    "spotifan.audio.loopback",
    "spotifan.spotify.windows_media",
    "spotifan.spotify.web_api",
    "pyaudiowpatch",
    "clr",
]

# pythonnet ve clr_loader .NET koprusu icin gerekli dosyalar
for pkg in ("pythonnet", "clr_loader"):
    try:
        p_datas, p_bins, p_hidden = collect_all(pkg)
        datas += p_datas
        binaries += p_bins
        hiddenimports += p_hidden
    except Exception:
        pass

# LibreHardwareMonitorLib.dll ve HidSharp.dll varsa .exe icine gom
if LIBS_DIR.exists():
    for dll in LIBS_DIR.glob("*.dll"):
        datas.append((str(dll), "libs"))

a = Analysis(
    [str(ROOT / "spotifan" / "__main__.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "customtkinter", "matplotlib", "PIL"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="SpotiFan",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    uac_admin=True,
)
