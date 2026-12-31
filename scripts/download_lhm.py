"""LibreHardwareMonitorLib.dll dosyasini resmi GitHub surumunden libs/ klasorune indirir."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from spotifan.hardware.lhm_downloader import download_lhm_dll


def main() -> int:
    try:
        dll_path = download_lhm_dll(ROOT / "libs")
        print(f"[OK] Hazir: {dll_path}")
        return 0
    except Exception as exc:
        print(f"[HATA] {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
