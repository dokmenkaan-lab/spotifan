"""LibreHardwareMonitorLib.dll dosyasini resmi GitHub surumunden libs/ klasorune indirir."""

from __future__ import annotations

import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

API_URL = "https://api.github.com/repos/LibreHardwareMonitor/LibreHardwareMonitor/releases/latest"
LIBS_DIR = Path(__file__).resolve().parent.parent / "libs"


def main() -> int:
    LIBS_DIR.mkdir(parents=True, exist_ok=True)
    target_dll = LIBS_DIR / "LibreHardwareMonitorLib.dll"
    if target_dll.exists():
        print(f"[OK] Zaten mevcut: {target_dll}")
        return 0

    print("LibreHardwareMonitor en son surumu sorgulaniyor...")
    req = urllib.request.Request(API_URL, headers={"User-Agent": "SpotiFan-Setup/1.0"})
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
        print("[HATA] Resmi surumde uygun .zip dosyasi bulunamadi.")
        return 1

    print(f"Indiriliyor: {zip_url}")
    dl_req = urllib.request.Request(zip_url, headers={"User-Agent": "SpotiFan-Setup/1.0"})
    with urllib.request.urlopen(dl_req, timeout=60) as resp:
        archive_bytes = resp.read()

    extracted = []
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
        for member in zf.namelist():
            base = Path(member).name
            if base in ("LibreHardwareMonitorLib.dll", "HidSharp.dll"):
                out_path = LIBS_DIR / base
                out_path.write_bytes(zf.read(member))
                extracted.append(out_path)

    if not target_dll.exists():
        print("[HATA] Arsiv icinde LibreHardwareMonitorLib.dll bulunamadi.")
        return 1

    print("[OK] Basariyla indirildi:")
    for path in extracted:
        print(f"  - {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
