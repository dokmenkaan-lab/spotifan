"""Gercek laptop fan yoneticisi: NBFC (EC) + LHM + NVML (GPU) + EC-kilitli Termal Surucu."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Dict, List, Optional

from spotifan.hardware.base import FanBackend, FanInfo, ThermalSnapshot
from spotifan.hardware.linux_hwmon import LinuxHwmonBackend
from spotifan.hardware.windows_lhm import WindowsLHMBackend
from spotifan.hardware.windows_nbfc import WindowsNBFCBackend
from spotifan.hardware.windows_nvml import WindowsNVMLBackend
from spotifan.hardware.windows_thermal_load import ThermalLoadFanBackend

logger = logging.getLogger(__name__)


class LaptopFanManager(FanBackend):
    """Yalnizca gercek donanim fanlarini tarar ve yonetir (sanal fan yoktur).

    Windows'ta sirasiyla:
      1. NoteBook FanControl (NBFC) — laptop Embedded Controller (EC) CPU/GPU fanlari
      2. LibreHardwareMonitorLib.dll — laptop GPU ve desteklenen anakart/EC fanlari + sicakliklar
      3. NVIDIA NVML (nvml.dll) — dogrudan NVIDIA GPU fan kontrolu + GPU sicakligi
      4. (Opsiyonel / EC kilitliyse) ThermalLoadFanBackend — kontrollu CPU yukuyle gercek laptop fanini surer
    """

    backend_id = "laptop_hardware"
    display_name = "Gercek Laptop Donanimi"

    def __init__(self, lhm_dll_path: str | Path = "libs/LibreHardwareMonitorLib.dll") -> None:
        self.lhm_dll_path = Path(lhm_dll_path)
        self._backends: List[FanBackend] = []
        self._fan_owner: Dict[str, FanBackend] = {}
        self.active_sources: List[str] = []
        self.probe_errors: List[str] = []
        self.thermal_fallback_enabled: bool = False

    def enable_thermal_fallback(self, enabled: bool) -> None:
        self.thermal_fallback_enabled = enabled
        self.connect()

    def connect(self) -> None:
        self.close()
        self._backends = []
        self._fan_owner = {}
        self.active_sources = []
        self.probe_errors = []

        direct_fan_count = 0

        if sys.platform == "win32":
            # 1) NoteBook FanControl (EC)
            nbfc = WindowsNBFCBackend()
            try:
                nbfc.connect()
                nbfc_fans = nbfc.list_fans()
                if nbfc_fans:
                    self._backends.append(nbfc)
                    self.active_sources.append(f"NBFC ({len(nbfc_fans)} fan)")
                    direct_fan_count += len(nbfc_fans)
                    for f in nbfc_fans:
                        self._fan_owner[f.fan_id] = nbfc
            except Exception as exc:
                self.probe_errors.append(f"NBFC: {exc}")

            # 2) LibreHardwareMonitor (GPU + EC + Sicaklik sensorleri)
            lhm = WindowsLHMBackend(dll_path=self.lhm_dll_path)
            try:
                lhm.connect()
                self._backends.append(lhm)
                lhm_fans = lhm.list_fans()
                if lhm_fans:
                    self.active_sources.append(f"LHM ({len(lhm_fans)} fan)")
                    direct_fan_count += len(lhm_fans)
                    for f in lhm_fans:
                        self._fan_owner[f.fan_id] = lhm
                else:
                    self.active_sources.append("LHM (sicaklik)")
            except Exception as exc:
                self.probe_errors.append(f"LHM: {exc}")

            # 3) NVIDIA NVML (nvml.dll - dogrudan GPU fan kontrolu)
            nvml = WindowsNVMLBackend()
            try:
                nvml.connect()
                nvml_fans = nvml.list_fans()
                if nvml_fans:
                    self._backends.append(nvml)
                    self.active_sources.append(f"NVML ({len(nvml_fans)} fan)")
                    direct_fan_count += len(nvml_fans)
                    for f in nvml_fans:
                        self._fan_owner[f.fan_id] = nvml
                else:
                    # Sicaklik okumasi icin yine de ekle
                    self._backends.append(nvml)
            except Exception as exc:
                self.probe_errors.append(f"NVML: {exc}")
        elif sys.platform.startswith("linux"):
            hw = LinuxHwmonBackend()
            try:
                hw.connect()
                hw_fans = hw.list_fans()
                if hw_fans:
                    self._backends.append(hw)
                    self.active_sources.append(f"hwmon ({len(hw_fans)} fan)")
                    direct_fan_count += len(hw_fans)
                    for f in hw_fans:
                        self._fan_owner[f.fan_id] = hw
                else:
                    self.probe_errors.append("Linux hwmon uzerinde kontrol edilebilir PWM fan bulunamadi.")
            except Exception as exc:
                self.probe_errors.append(f"hwmon: {exc}")
        else:
            self.probe_errors.append(f"Bu platform ({sys.platform}) icin dogrudan PWM arka ucu yok.")

        # 4) Dogrudan PWM kilitliyse ve kullanici onayladiysa EC-kilitli gercek fan termal surucusu
        if direct_fan_count == 0 and self.thermal_fallback_enabled:
            thermal = ThermalLoadFanBackend()
            thermal.connect()
            self._backends.append(thermal)
            self.active_sources.append("Termal/Yuk (EC Kilitli)")
            for f in thermal.list_fans():
                self._fan_owner[f.fan_id] = thermal

        if self.active_sources:
            self.display_name = " + ".join(self.active_sources)
        else:
            self.display_name = "Donanim Fan Bulunamadi"

    def list_fans(self) -> List[FanInfo]:
        all_fans: List[FanInfo] = []
        self._fan_owner.clear()
        for backend in self._backends:
            try:
                for fan in backend.list_fans():
                    self._fan_owner[fan.fan_id] = backend
                    all_fans.append(fan)
            except Exception as exc:
                logger.debug("Fan listesi okunamadi (%s): %s", backend.backend_id, exc)
        return all_fans

    def set_fan_pwm(self, fan_id: str, duty_percent: float) -> None:
        owner = self._fan_owner.get(fan_id)
        if owner is None:
            return
        owner.set_fan_pwm(fan_id, duty_percent)

    def restore_all_auto(self) -> None:
        for backend in self._backends:
            try:
                backend.restore_all_auto()
            except Exception as exc:
                logger.warning("Otomatik moda donus hatasi (%s): %s", backend.backend_id, exc)

    def on_thermal_override(self) -> None:
        for backend in self._backends:
            try:
                backend.on_thermal_override()
            except Exception as exc:
                logger.warning("Termal koruma hatasi (%s): %s", backend.backend_id, exc)

    def read_thermals(self) -> ThermalSnapshot:
        cpu_temp: Optional[float] = None
        gpu_temp: Optional[float] = None
        max_temp: Optional[float] = None
        hottest = "Bilinmiyor"

        for backend in self._backends:
            try:
                snap = backend.read_thermals()
            except Exception:
                continue
            if snap.cpu_temp_c is not None and (cpu_temp is None or snap.cpu_temp_c > cpu_temp):
                cpu_temp = snap.cpu_temp_c
            if snap.gpu_temp_c is not None and (gpu_temp is None or snap.gpu_temp_c > gpu_temp):
                gpu_temp = snap.gpu_temp_c
            if snap.max_temp_c is not None and (max_temp is None or snap.max_temp_c > max_temp):
                max_temp = snap.max_temp_c
                hottest = snap.hottest_sensor

        return ThermalSnapshot(
            cpu_temp_c=cpu_temp,
            gpu_temp_c=gpu_temp,
            max_temp_c=max_temp,
            hottest_sensor=hottest,
        )

    def close(self) -> None:
        for backend in self._backends:
            try:
                backend.close()
            except Exception:
                pass
        self._backends.clear()
        self._fan_owner.clear()
