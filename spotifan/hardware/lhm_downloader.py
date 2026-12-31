"""LibreHardwareMonitorLib.dll yol cozumleme (PyInstaller destekli) ve otomatik indirme."""

from __future__ import annotations

import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import List


API_URL = "https://api.github.com/repos/LibreHardwareMonitor/LibreHardwareMonitor/releases/latest"


def get_app_base_dir() -> Path:
    """Uygulamanin kok klasorunu dondurur (PyInstaller frozen .exe uyumlu)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def resolve_lhm_dll_path(configured_path: str | Path = "libs/LibreHardwareMonitorLib.dll") -> Path:
    """LibreHardwareMonitorLib.dll dosyasini CWD, exe yani ve PyInstaller _MEIPASS icinde arar."""
    cfg = Path(configured_path)
    candidates: List[Path] = []
    if cfg.is_absolute():
        candidates.append(cfg)
    else:
        candidates.append(Path.cwd() / cfg)
        candidates.append(get_app_base_dir() / cfg)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / cfg)
            candidates.append(Path(meipass) / "libs" / "LibreHardwareMonitorLib.dll")

    for path in candidates:
        if path.exists():
            return path.resolve()
    return (get_app_base_dir() / cfg).resolve()


def download_lhm_dll(target_dir: str | Path | None = None) -> Path:
    """Resmi GitHub surumunden LibreHardwareMonitorLib.dll ve HidSharp.dll indirir."""
    libs_dir = Path(target_dir) if target_dir is not None else (get_app_base_dir() / "libs")
    libs_dir.mkdir(parents=True, exist_ok=True)
    target_dll = libs_dir / "LibreHardwareMonitorLib.dll"
    if target_dll.exists():
        return target_dll

    req = urllib.request.Request(API_URL, headers={"User-Agent": "SpotiFan-Setup/1.1"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        release = json.loads(resp.read().decode("utf-8"))

    zip_url = None
    for asset in release.get("assets", []):
        name = str(asset.get("name", ""))
        if name.lower().endswith(".zip") and "net472" in name.lower():
            zip_url = asset.get("browser_download_url")
            break
    if not zip_url:
        for asset in release.get("assets", []):
            name = str(asset.get("name", ""))
            if name.lower().endswith(".zip"):
                zip_url = asset.get("browser_download_url")
                break

    if not zip_url:
        raise RuntimeError("LibreHardwareMonitor resmi surumunde uygun .zip dosyasi bulunamadi.")

    dl_req = urllib.request.Request(zip_url, headers={"User-Agent": "SpotiFan-Setup/1.1"})
    with urllib.request.urlopen(dl_req, timeout=60) as resp:
        archive_bytes = resp.read()

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
        for member in zf.namelist():
            base = Path(member).name
            if base in ("LibreHardwareMonitorLib.dll", "HidSharp.dll"):
                (libs_dir / base).write_bytes(zf.read(member))

    if not target_dll.exists():
        raise RuntimeError("Indirilen arsivde LibreHardwareMonitorLib.dll bulunamadi.")
    return target_dll
