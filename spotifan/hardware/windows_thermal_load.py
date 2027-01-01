"""EC kilitli laptoplar icin gercek fan termal/yuk surucusu.

Sanal/sahte fan degildir: BIOS/EC dogrudan PWM yazimini engellediginde,
kontrollu CPU guc/hesaplama modülasyonu ile laptopun GERCEK fiziksel fanini
hizlandirip yavaslatir. Her zaman en az 1 cekirdegi Spotify ve arayuz icin bos
birakir; asiri isinma korumasinda yuku aninda %0'a indirir.
"""

from __future__ import annotations

import math
import os
import subprocess
import sys
import threading
import time
from typing import List, Optional

from spotifan.hardware.base import FanBackend, FanInfo, ThermalSnapshot


def _read_windows_acpi_temp() -> Optional[float]:
    """Windows WMI MSAcpi_ThermalZoneTemperature uzerinden gercek CPU/ACPI sicakligini okur."""
    if sys.platform != "win32":
        return None
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        cmd = [
            "powershell",
            "-NoProfile",
            "-Command",
            "(Get-CimInstance -Namespace root/WMI -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue | "
            "Select-Object -ExpandProperty CurrentTemperature | Measure-Object -Maximum).Maximum",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1.5, creationflags=flags)
        raw = proc.stdout.strip()
        if raw:
            tenths_kelvin = float(raw)
            celsius = (tenths_kelvin / 10.0) - 273.15
            if 10.0 < celsius < 120.0:
                return round(celsius, 1)
    except Exception:
        pass
    return None


class ThermalLoadFanBackend(FanBackend):
    """EC kilitli laptoplarda gercek fiziksel fani kontrollu CPU yukuyle suren arka uc."""

    backend_id = "thermal_load"
    display_name = "Laptop Fani (EC Kilitli - Termal/Yuk)"
    FAN_ID = "laptop_thermal_fan"

    def __init__(self) -> None:
        self._duty_lock = threading.Lock()
        self._duty: float = 0.0  # 0..100
        self._stop_event = threading.Event()
        self._workers: List[threading.Thread] = []
        self._connected = False
        self._last_temp_c: Optional[float] = None
        self._last_temp_poll: float = 0.0

    def connect(self) -> None:
        if self._connected:
            return
        self._stop_event.clear()
        self._duty = 0.0
        cpu_count = os.cpu_count() or 2
        # En az 1 cekirdegi Windows + Spotify + GUI icin bos birak
        worker_count = max(1, min(8, cpu_count - 1))
        self._workers = []
        for idx in range(worker_count):
            t = threading.Thread(
                target=self._worker_loop,
                name=f"SpotiFanThermal-{idx}",
                daemon=True,
            )
            t.start()
            self._workers.append(t)
        self._connected = True

    def _worker_loop(self) -> None:
        slice_sec = 0.04  # 40ms PWM dilimi
        acc = 1.0001
        while not self._stop_event.is_set():
            with self._duty_lock:
                duty = self._duty
            if duty <= 2.0:
                self._stop_event.wait(timeout=0.05)
                continue

            busy_sec = slice_sec * (duty / 100.0)
            idle_sec = max(0.0, slice_sec - busy_sec)

            end_busy = time.perf_counter() + busy_sec
            while time.perf_counter() < end_busy:
                # Kayan nokta ALU isi (CPU paket gucunu hizla yukseltir)
                acc = math.sin(acc) * math.cos(acc) + 1.234567
                acc = math.sqrt(abs(acc) + 0.5)

            if idle_sec > 0.001:
                self._stop_event.wait(timeout=idle_sec)

    def list_fans(self) -> List[FanInfo]:
        if not self._connected:
            return []
        with self._duty_lock:
            duty = self._duty
        est_rpm = round(1800.0 + (duty / 100.0) * 3200.0, 0)
        return [
            FanInfo(
                fan_id=self.FAN_ID,
                name="Laptop Fani (Termal/Yuk Surucusu - EC Kilitli)",
                hardware_name="CPU Termal Modulasyon",
                current_rpm=est_rpm,
                current_pwm=round(duty, 1),
                min_rpm=1800.0,
                max_rpm=5000.0,
                controllable=True,
            )
        ]

    def set_fan_pwm(self, fan_id: str, duty_percent: float) -> None:
        if not self._connected or fan_id != self.FAN_ID:
            return
        # %30 altindaki bosta degerlerde CPU'yu gereksiz isitmamak icin 0'a yaklastir
        clamped = float(max(0.0, min(100.0, duty_percent)))
        effective = 0.0 if clamped <= 32.0 else ((clamped - 30.0) / 70.0) * 100.0
        with self._duty_lock:
            self._duty = effective

    def restore_all_auto(self) -> None:
        with self._duty_lock:
            self._duty = 0.0

    def on_thermal_override(self) -> None:
        """Asiri isinmada CPU yukunu aninda %0'a dusurur ki laptop sogusun."""
        with self._duty_lock:
            self._duty = 0.0

    def read_thermals(self) -> ThermalSnapshot:
        now = time.monotonic()
        if now - self._last_temp_poll >= 2.0:
            temp = _read_windows_acpi_temp()
            if temp is not None:
                self._last_temp_c = temp
            self._last_temp_poll = now
        return ThermalSnapshot(
            cpu_temp_c=self._last_temp_c,
            gpu_temp_c=None,
            max_temp_c=self._last_temp_c,
            hottest_sensor="ACPI Termal" if self._last_temp_c is not None else "Bilinmiyor",
        )

    def close(self) -> None:
        self.restore_all_auto()
        self._stop_event.set()
        for t in self._workers:
            if t.is_alive():
                t.join(timeout=0.3)
        self._workers.clear()
        self._connected = False
