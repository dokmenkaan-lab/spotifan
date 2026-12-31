"""Fiziksel atalet (inertia) ve sicaklik modelli sanal fan simulatoru."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, List

from spotifan.hardware.base import FanBackend, FanInfo, ThermalSnapshot


@dataclass
class _VirtualFanState:
    info: FanInfo
    target_pwm: float
    tau_sec: float  # Hizlanma/yavaslama atalet zaman sabiti (saniye)


class SimulatedFanBackend(FanBackend):
    """Donanim erisimi veya yonetici yetkisi olmadan guvenli test icin sanal fan arka ucu."""

    backend_id = "simulator"
    display_name = "Simulasyon Modu (Sanal 3 Fan)"

    def __init__(self, initial_cpu_temp: float = 52.0, initial_gpu_temp: float = 48.0) -> None:
        self._fans: Dict[str, _VirtualFanState] = {}
        self._cpu_temp = initial_cpu_temp
        self._gpu_temp = initial_gpu_temp
        self._last_tick = time.monotonic()

    def connect(self) -> None:
        self._last_tick = time.monotonic()
        self._fans = {
            "sim_cpu": _VirtualFanState(
                info=FanInfo(
                    fan_id="sim_cpu",
                    name="CPU Fani (Sanal)",
                    hardware_name="SpotiFan Simulator",
                    current_rpm=1100.0,
                    current_pwm=35.0,
                    min_rpm=750.0,
                    max_rpm=2600.0,
                    controllable=True,
                ),
                target_pwm=35.0,
                tau_sec=0.18,
            ),
            "sim_case1": _VirtualFanState(
                info=FanInfo(
                    fan_id="sim_case1",
                    name="Kasa Fani #1 - Bas (Sanal)",
                    hardware_name="SpotiFan Simulator",
                    current_rpm=950.0,
                    current_pwm=30.0,
                    min_rpm=650.0,
                    max_rpm=2200.0,
                    controllable=True,
                ),
                target_pwm=30.0,
                tau_sec=0.22,
            ),
            "sim_gpu": _VirtualFanState(
                info=FanInfo(
                    fan_id="sim_gpu",
                    name="GPU Fani - Tiz (Sanal)",
                    hardware_name="SpotiFan Simulator",
                    current_rpm=1300.0,
                    current_pwm=40.0,
                    min_rpm=900.0,
                    max_rpm=3000.0,
                    controllable=True,
                ),
                target_pwm=40.0,
                tau_sec=0.16,
            ),
        }

    def step_physics(self, dt: float | None = None) -> None:
        """Fan atalet fizigini ve basit sicaklik modelini gunceller."""
        now = time.monotonic()
        if dt is None:
            dt = max(0.0, min(1.0, now - self._last_tick))
        self._last_tick = now
        if dt <= 0:
            return

        avg_pwm = 0.0
        for st in self._fans.values():
            alpha = min(1.0, dt / max(0.05, st.tau_sec))
            st.info.current_pwm += alpha * (st.target_pwm - st.info.current_pwm)
            ratio = max(0.0, min(1.0, st.info.current_pwm / 100.0))
            st.info.current_rpm = st.info.min_rpm + ratio * (st.info.max_rpm - st.info.min_rpm)
            avg_pwm += st.info.current_pwm

        if self._fans:
            avg_pwm /= len(self._fans)
            # Yuksek fan hizi sicakligi hafifce dusurur, dusuk fan hizi yukseltir
            eq_cpu = 64.0 - (avg_pwm * 0.22)
            eq_gpu = 58.0 - (avg_pwm * 0.18)
            self._cpu_temp += min(1.0, dt * 0.15) * (eq_cpu - self._cpu_temp)
            self._gpu_temp += min(1.0, dt * 0.15) * (eq_gpu - self._gpu_temp)

    def list_fans(self) -> List[FanInfo]:
        self.step_physics()
        return [FanInfo(**st.info.__dict__) for st in self._fans.values()]

    def set_fan_pwm(self, fan_id: str, duty_percent: float) -> None:
        st = self._fans.get(fan_id)
        if st is None:
            return
        st.target_pwm = float(max(0.0, min(100.0, duty_percent)))

    def restore_all_auto(self) -> None:
        for st in self._fans.values():
            st.target_pwm = 40.0

    def read_thermals(self) -> ThermalSnapshot:
        self.step_physics()
        max_t = max(self._cpu_temp, self._gpu_temp)
        hottest = "CPU (Sanal)" if self._cpu_temp >= self._gpu_temp else "GPU (Sanal)"
        return ThermalSnapshot(
            cpu_temp_c=round(self._cpu_temp, 1),
            gpu_temp_c=round(self._gpu_temp, 1),
            max_temp_c=round(max_t, 1),
            hottest_sensor=hottest,
        )
