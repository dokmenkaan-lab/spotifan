"""Windows laptop model bilgisi ve donanim surucu durumunu okuyan yardimci modul."""

from __future__ import annotations

import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from spotifan.hardware.windows_lhm import is_windows_admin


NBFC_CANDIDATE_PATHS = (
    Path(r"C:\Program Files (x86)\NoteBook FanControl\nbfc.exe"),
    Path(r"C:\Program Files\NoteBook FanControl\nbfc.exe"),
    Path(r"C:\Program Files\nbfc\nbfc.exe"),
)


@dataclass
class LaptopDiagnostics:
    """Bilgisayarin model ve gercek fan kontrol gereksinimleri ozeti."""

    manufacturer: str = "Bilinmiyor"
    model: str = "Bilinmiyor"
    is_admin: bool = False
    lhm_dll_found: bool = False
    pythonnet_installed: bool = False
    nbfc_path: Optional[str] = None

    @property
    def device_label(self) -> str:
        if self.manufacturer != "Bilinmiyor" and self.model != "Bilinmiyor":
            if self.manufacturer.lower() in self.model.lower():
                return self.model
            return f"{self.manufacturer} {self.model}"
        if self.model != "Bilinmiyor":
            return self.model
        return "Windows Laptop"


def find_nbfc_executable() -> Optional[str]:
    """Sistemde kurulu NoteBook FanControl (nbfc.exe / nbfc) yolunu bulur."""
    for name in ("nbfc", "nbfc.exe"):
        found = shutil.which(name)
        if found:
            return found
    if sys.platform == "win32":
        for path in NBFC_CANDIDATE_PATHS:
            if path.exists():
                return str(path)
    return None


def _read_windows_bios_info() -> tuple[str, str]:
    if sys.platform != "win32":
        return "Bilinmiyor", "Bilinmiyor"
    try:
        import winreg  # type: ignore

        key_path = r"HARDWARE\DESCRIPTION\System\BIOS"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            mfg, _ = winreg.QueryValueEx(key, "SystemManufacturer")
            model, _ = winreg.QueryValueEx(key, "SystemProductName")
            return str(mfg).strip() or "Bilinmiyor", str(model).strip() or "Bilinmiyor"
    except Exception:
        return "Bilinmiyor", "Bilinmiyor"


def collect_laptop_diagnostics(lhm_dll_path: str | Path = "libs/LibreHardwareMonitorLib.dll") -> LaptopDiagnostics:
    from spotifan.hardware.lhm_downloader import resolve_lhm_dll_path

    mfg, model = _read_windows_bios_info()
    try:
        import clr  # type: ignore  # noqa: F401

        has_pythonnet = True
    except ImportError:
        has_pythonnet = False

    return LaptopDiagnostics(
        manufacturer=mfg,
        model=model,
        is_admin=is_windows_admin(),
        lhm_dll_found=resolve_lhm_dll_path(lhm_dll_path).exists(),
        pythonnet_installed=has_pythonnet,
        nbfc_path=find_nbfc_executable(),
    )
