"""NoteBook FanControl (NBFC) uzerinden gercek laptop EC fan kontrol arka ucu."""

from __future__ import annotations

import logging
import re
import subprocess
import sys
from typing import Dict, List, Optional

from spotifan.hardware.base import FanBackend, FanInfo, ThermalSnapshot
from spotifan.hardware.laptop_info import find_nbfc_executable

logger = logging.getLogger(__name__)


def _creation_flags() -> int:
    if sys.platform == "win32":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return 0


def parse_nbfc_status_output(text: str) -> tuple[Optional[float], List[FanInfo]]:
    """`nbfc status --all` ciktisini ayristirir (sicaklik ve gercek fan listesi)."""
    temp_c: Optional[float] = None
    fans: List[FanInfo] = []

    current_name: Optional[str] = None
    current_speed: float = 0.0
    fan_index = 0

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        m_temp = re.match(r"^Temperature\s*:\s*([0-9]+(?:\.[0-9]+)?)", line, re.IGNORECASE)
        if m_temp:
            temp_c = float(m_temp.group(1))
            continue

        m_name = re.match(r"^Fan display name\s*:\s*(.+)$", line, re.IGNORECASE)
        if m_name:
            if current_name is not None:
                fans.append(
                    FanInfo(
                        fan_id=f"nbfc:{fan_index}",
                        name=f"{current_name} [EC]",
                        hardware_name="Laptop EC (NBFC)",
                        current_rpm=round(1800.0 + (current_speed / 100.0) * 3400.0, 0),
                        current_pwm=current_speed,
                        min_rpm=1800.0,
                        max_rpm=5200.0,
                        controllable=True,
                    )
                )
                fan_index += 1
            current_name = m_name.group(1).strip()
            current_speed = 0.0
            continue

        m_spd = re.match(
            r"^(?:Current fan speed|Target fan speed)\s*:\s*([0-9]+(?:\.[0-9]+)?)",
            line,
            re.IGNORECASE,
        )
        if m_spd and current_name is not None:
            current_speed = float(m_spd.group(1))
            continue

    if current_name is not None:
        fans.append(
            FanInfo(
                fan_id=f"nbfc:{fan_index}",
                name=f"{current_name} [EC]",
                hardware_name="Laptop EC (NBFC)",
                current_rpm=round(1800.0 + (current_speed / 100.0) * 3400.0, 0),
                current_pwm=current_speed,
                min_rpm=1800.0,
                max_rpm=5200.0,
                controllable=True,
            )
        )

    return temp_c, fans


class WindowsNBFCBackend(FanBackend):
    """NoteBook FanControl (NBFC) CLI ile gercek laptop EC fanlarini kontrol eder."""

    backend_id = "windows_nbfc"
    display_name = "Laptop EC (NBFC)"

    def __init__(self, executable: Optional[str] = None) -> None:
        self.executable = executable or find_nbfc_executable()
        self._fans: Dict[str, FanInfo] = {}
        self._last_temp_c: Optional[float] = None
        self._connected = False

    def _run_nbfc(self, args: List[str], timeout: float = 3.0) -> str:
        if not self.executable:
            raise FileNotFoundError("NoteBook FanControl (nbfc.exe) bulunamadi.")
        proc = subprocess.run(
            [self.executable, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_creation_flags(),
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout).strip()
            raise RuntimeError(err or f"nbfc hata kodu: {proc.returncode}")
        return proc.stdout

    def connect(self) -> None:
        if not self.executable:
            self.executable = find_nbfc_executable()
        if not self.executable:
            raise FileNotFoundError("NoteBook FanControl (nbfc.exe) sistemde kurulu degil.")

        out = self._run_nbfc(["status", "--all"])
        temp_c, fans = parse_nbfc_status_output(out)
        if not fans:
            raise RuntimeError(
                "NBFC kurulu ancak aktif bir laptop profili secili degil "
                "(`nbfc config --recommend` ile profil secin)."
            )
        self._last_temp_c = temp_c
        self._fans = {f.fan_id: f for f in fans}
        self._connected = True

    def list_fans(self) -> List[FanInfo]:
        if not self._connected:
            return []
        try:
            out = self._run_nbfc(["status", "--all"], timeout=2.0)
            temp_c, fans = parse_nbfc_status_output(out)
            if temp_c is not None:
                self._last_temp_c = temp_c
            if fans:
                self._fans = {f.fan_id: f for f in fans}
        except Exception as exc:
            logger.debug("NBFC status okunamadi: %s", exc)
        return [FanInfo(**f.__dict__) for f in self._fans.values()]

    def set_fan_pwm(self, fan_id: str, duty_percent: float) -> None:
        if not self._connected or fan_id not in self._fans:
            return
        idx = fan_id.split(":")[-1]
        clamped = float(max(0.0, min(100.0, duty_percent)))
        try:
            self._run_nbfc(["set", "-f", idx, "-s", f"{clamped:.0f}"], timeout=2.0)
            self._fans[fan_id].current_pwm = clamped
        except Exception as exc:
            logger.warning("NBFC fan hizi ayarlanamadi (%s): %s", fan_id, exc)

    def restore_all_auto(self) -> None:
        if not self._connected:
            return
        for fan_id in list(self._fans.keys()):
            idx = fan_id.split(":")[-1]
            try:
                self._run_nbfc(["set", "-f", idx, "-a"], timeout=2.0)
            except Exception as exc:
                logger.warning("NBFC fan otomatik moda alinamadi (%s): %s", fan_id, exc)

    def read_thermals(self) -> ThermalSnapshot:
        return ThermalSnapshot(
            cpu_temp_c=self._last_temp_c,
            gpu_temp_c=None,
            max_temp_c=self._last_temp_c,
            hottest_sensor="Laptop EC" if self._last_temp_c is not None else "Bilinmiyor",
        )
