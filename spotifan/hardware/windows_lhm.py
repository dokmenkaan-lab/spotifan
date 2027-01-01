"""Windows gercek fan kontrolu: LibreHardwareMonitorLib.dll (pythonnet) arka ucu."""

from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from spotifan.hardware.base import FanBackend, FanInfo, ThermalSnapshot
from spotifan.hardware.lhm_downloader import resolve_lhm_dll_path

logger = logging.getLogger(__name__)


def is_windows_admin() -> bool:
    """Windows'ta Yonetici (Administrator) yetkisiyle calisip calismadigini kontrol eder."""
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except Exception:
        return False


class WindowsLHMBackend(FanBackend):
    """LibreHardwareMonitorLib.dll uzerinden anakart ve GPU fanlarini PWM ile kontrol eder.

    Gereksinimler (Windows):
    - Yonetici olarak calistirma (Run as Administrator)
    - `pip install pythonnet`
    - `libs/LibreHardwareMonitorLib.dll` (otomatik indirme: `python scripts/download_lhm.py`)
    """

    backend_id = "windows_lhm"
    display_name = "Windows Donanim (LibreHardwareMonitor)"

    def __init__(self, dll_path: str | Path = "libs/LibreHardwareMonitorLib.dll") -> None:
        self.dll_path = Path(dll_path)
        self._computer: Any = None
        self._controls: Dict[str, Any] = {}
        self._rpm_sensors: Dict[str, Any] = {}
        self._fan_meta: Dict[str, FanInfo] = {}
        self._temp_sensors: List[tuple[str, str, Any]] = []
        self._connected = False

    def connect(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("WindowsLHMBackend yalnizca Windows'ta calisir.")

        if not is_windows_admin():
            raise PermissionError(
                "Gercek fan kontrolu icin uygulamayi 'Yonetici olarak calistir' "
                "(Run as Administrator) ile acmalisiniz."
            )

        resolved_dll = resolve_lhm_dll_path(self.dll_path)
        if not resolved_dll.exists():
            raise FileNotFoundError(
                f"LibreHardwareMonitorLib.dll bulunamadi: {resolved_dll}\n"
                "Indirmek icin su komutu calistirin: python scripts/download_lhm.py"
            )

        import os

        dll_dir = str(resolved_dll.parent)
        if dll_dir not in sys.path:
            sys.path.insert(0, dll_dir)
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(dll_dir)
            except OSError:
                pass

        try:
            import clr  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "pythonnet kurulu degil. Kurmak icin: pip install pythonnet"
            ) from exc

        clr.AddReference(str(resolved_dll))
        from LibreHardwareMonitor.Hardware import Computer, SensorType  # type: ignore

        computer = Computer()
        computer.IsMotherboardEnabled = True
        computer.IsControllerEnabled = True
        computer.IsCpuEnabled = True
        computer.IsGpuEnabled = True
        computer.Open()
        self._computer = computer
        self._controls.clear()
        self._rpm_sensors.clear()
        self._fan_meta.clear()
        self._temp_sensors.clear()

        self._scan_hardware(SensorType)
        self._connected = True

    def _scan_hardware(self, sensor_type: Any) -> None:
        """Anakart SuperIO, harici fan kontrolculeri ve GPU sensorlerini tarar."""
        assert self._computer is not None

        def _visit(hw: Any) -> None:
            hw.Update()
            hw_name = str(hw.Name)
            hw_type = str(hw.HardwareType)

            controls_by_idx: Dict[int, Any] = {}
            fans_by_idx: Dict[int, Any] = {}

            for sensor in hw.Sensors:
                s_type = sensor.SensorType
                if s_type == sensor_type.Control and sensor.Control is not None:
                    controls_by_idx[int(sensor.Index)] = sensor
                elif s_type == sensor_type.Fan:
                    fans_by_idx[int(sensor.Index)] = sensor
                elif s_type == sensor_type.Temperature:
                    self._temp_sensors.append((hw_type, f"{hw_name} / {sensor.Name}", sensor))

            for idx, ctrl_sensor in controls_by_idx.items():
                fan_id = f"{hw.Identifier}/{idx}"
                rpm_sensor = fans_by_idx.get(idx)
                rpm_val = float(rpm_sensor.Value) if (rpm_sensor and rpm_sensor.Value is not None) else 0.0
                pwm_val = float(ctrl_sensor.Value) if ctrl_sensor.Value is not None else 50.0
                self._controls[fan_id] = ctrl_sensor
                if rpm_sensor is not None:
                    self._rpm_sensors[fan_id] = rpm_sensor
                self._fan_meta[fan_id] = FanInfo(
                    fan_id=fan_id,
                    name=f"{ctrl_sensor.Name} ({hw_name})",
                    hardware_name=hw_name,
                    current_rpm=rpm_val,
                    current_pwm=pwm_val,
                    min_rpm=1800.0,
                    max_rpm=5200.0,
                    controllable=True,
                )

            for sub in hw.SubHardware:
                _visit(sub)

        for hw in self._computer.Hardware:
            _visit(hw)

    def _update_all(self) -> None:
        if self._computer is None:
            return
        for hw in self._computer.Hardware:
            hw.Update()
            for sub in hw.SubHardware:
                sub.Update()

    def list_fans(self) -> List[FanInfo]:
        if not self._connected:
            return []
        self._update_all()
        result: List[FanInfo] = []
        for fan_id, info in self._fan_meta.items():
            ctrl_sensor = self._controls.get(fan_id)
            rpm_sensor = self._rpm_sensors.get(fan_id)
            if ctrl_sensor is not None and ctrl_sensor.Value is not None:
                info.current_pwm = float(ctrl_sensor.Value)
            if rpm_sensor is not None and rpm_sensor.Value is not None:
                info.current_rpm = float(rpm_sensor.Value)
            result.append(
                FanInfo(
                    fan_id=info.fan_id,
                    name=info.name,
                    hardware_name=info.hardware_name,
                    current_rpm=info.current_rpm,
                    current_pwm=info.current_pwm,
                    min_rpm=info.min_rpm,
                    max_rpm=info.max_rpm,
                    controllable=info.controllable,
                )
            )
        return result

    def set_fan_pwm(self, fan_id: str, duty_percent: float) -> None:
        ctrl_sensor = self._controls.get(fan_id)
        if ctrl_sensor is None or ctrl_sensor.Control is None:
            return
        clamped = float(max(0.0, min(100.0, duty_percent)))
        try:
            ctrl_sensor.Control.SetSoftware(clamped)
            if fan_id in self._fan_meta:
                self._fan_meta[fan_id].current_pwm = clamped
        except Exception as exc:
            logger.warning("Fan PWM ayarlanamadi (%s): %s", fan_id, exc)

    def restore_all_auto(self) -> None:
        for fan_id, ctrl_sensor in self._controls.items():
            try:
                if ctrl_sensor.Control is not None:
                    ctrl_sensor.Control.SetDefault()
            except Exception as exc:
                logger.warning("Fan otomatik moda alinamadi (%s): %s", fan_id, exc)

    def read_thermals(self) -> ThermalSnapshot:
        if not self._connected:
            return ThermalSnapshot()
        self._update_all()
        cpu_temps: List[float] = []
        gpu_temps: List[float] = []
        max_temp: Optional[float] = None
        hottest = "Bilinmiyor"

        for hw_type, label, sensor in self._temp_sensors:
            val = sensor.Value
            if val is None:
                continue
            temp = float(val)
            if temp <= 0.0 or temp > 130.0:
                continue
            if "cpu" in hw_type.lower():
                cpu_temps.append(temp)
            elif "gpu" in hw_type.lower():
                gpu_temps.append(temp)
            if max_temp is None or temp > max_temp:
                max_temp = temp
                hottest = label

        return ThermalSnapshot(
            cpu_temp_c=max(cpu_temps) if cpu_temps else None,
            gpu_temp_c=max(gpu_temps) if gpu_temps else None,
            max_temp_c=max_temp,
            hottest_sensor=hottest,
        )

    def close(self) -> None:
        self.restore_all_auto()
        if self._computer is not None:
            try:
                self._computer.Close()
            except Exception:
                pass
            self._computer = None
        self._connected = False
