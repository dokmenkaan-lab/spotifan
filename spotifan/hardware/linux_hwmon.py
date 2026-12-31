"""Linux /sys/class/hwmon tabanli fan kontrol arka ucu (bonus platform destegi)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional

from spotifan.hardware.base import FanBackend, FanInfo, ThermalSnapshot

logger = logging.getLogger(__name__)


class LinuxHwmonBackend(FanBackend):
    """Linux sysfs hwmon PWM arayuzu uzerinden fanlari kontrol eder (root yetkisi gerekir)."""

    backend_id = "linux_hwmon"
    display_name = "Linux Donanim (hwmon)"

    def __init__(self, hwmon_root: Path = Path("/sys/class/hwmon")) -> None:
        self.hwmon_root = hwmon_root
        self._pwm_paths: Dict[str, Path] = {}
        self._enable_paths: Dict[str, Path] = {}
        self._rpm_paths: Dict[str, Path] = {}
        self._orig_enable: Dict[str, str] = {}
        self._fans: Dict[str, FanInfo] = {}

    def connect(self) -> None:
        self._pwm_paths.clear()
        self._enable_paths.clear()
        self._rpm_paths.clear()
        self._orig_enable.clear()
        self._fans.clear()

        if not self.hwmon_root.exists():
            return

        for hwmon_dir in sorted(self.hwmon_root.glob("hwmon*")):
            chip_name = self._read_text(hwmon_dir / "name") or hwmon_dir.name
            for pwm_file in sorted(hwmon_dir.glob("pwm[0-9]*")):
                if "_" in pwm_file.name:
                    continue
                idx = pwm_file.name.replace("pwm", "")
                enable_file = hwmon_dir / f"pwm{idx}_enable"
                rpm_file = hwmon_dir / f"fan{idx}_input"
                fan_id = f"{hwmon_dir.name}_pwm{idx}"

                self._pwm_paths[fan_id] = pwm_file
                if enable_file.exists():
                    self._enable_paths[fan_id] = enable_file
                    orig = self._read_text(enable_file)
                    if orig:
                        self._orig_enable[fan_id] = orig
                if rpm_file.exists():
                    self._rpm_paths[fan_id] = rpm_file

                self._fans[fan_id] = FanInfo(
                    fan_id=fan_id,
                    name=f"{chip_name} Fan {idx}",
                    hardware_name=chip_name,
                    current_rpm=self._read_float(rpm_file) or 0.0,
                    current_pwm=round(((self._read_float(pwm_file) or 128.0) / 255.0) * 100.0, 1),
                    controllable=True,
                )

    @staticmethod
    def _read_text(path: Path) -> Optional[str]:
        try:
            return path.read_text(encoding="utf-8").strip()
        except OSError:
            return None

    def _read_float(self, path: Optional[Path]) -> Optional[float]:
        if path is None:
            return None
        txt = self._read_text(path)
        if txt is None:
            return None
        try:
            return float(txt)
        except ValueError:
            return None

    def list_fans(self) -> List[FanInfo]:
        out: List[FanInfo] = []
        for fan_id, info in self._fans.items():
            rpm = self._read_float(self._rpm_paths.get(fan_id))
            pwm_raw = self._read_float(self._pwm_paths.get(fan_id))
            if rpm is not None:
                info.current_rpm = rpm
            if pwm_raw is not None:
                info.current_pwm = round((pwm_raw / 255.0) * 100.0, 1)
            out.append(FanInfo(**info.__dict__))
        return out

    def set_fan_pwm(self, fan_id: str, duty_percent: float) -> None:
        pwm_path = self._pwm_paths.get(fan_id)
        if pwm_path is None:
            return
        clamped = max(0.0, min(100.0, duty_percent))
        val_255 = int(round((clamped / 100.0) * 255.0))
        try:
            enable_path = self._enable_paths.get(fan_id)
            if enable_path is not None:
                enable_path.write_text("1", encoding="utf-8")
            pwm_path.write_text(str(val_255), encoding="utf-8")
            self._fans[fan_id].current_pwm = clamped
        except OSError as exc:
            logger.warning("hwmon PWM yazilamadi (%s): %s", fan_id, exc)

    def restore_all_auto(self) -> None:
        for fan_id, enable_path in self._enable_paths.items():
            orig = self._orig_enable.get(fan_id, "2")
            try:
                enable_path.write_text(orig, encoding="utf-8")
            except OSError:
                pass

    def read_thermals(self) -> ThermalSnapshot:
        temps: List[float] = []
        hottest = "Bilinmiyor"
        max_t: Optional[float] = None
        if self.hwmon_root.exists():
            for temp_file in self.hwmon_root.glob("hwmon*/temp*_input"):
                raw = self._read_float(temp_file)
                if raw is None:
                    continue
                c = raw / 1000.0 if raw > 200 else raw
                if 0 < c < 130:
                    temps.append(c)
                    if max_t is None or c > max_t:
                        max_t = c
                        hottest = temp_file.parent.name
        return ThermalSnapshot(cpu_temp_c=max_t, gpu_temp_c=None, max_temp_c=max_t, hottest_sensor=hottest)
