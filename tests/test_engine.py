"""Gercek laptop arka uc ayristirici ve motor testleri (test-only stub backend ile)."""

from __future__ import annotations

from typing import Dict, List

from spotifan.config import AppConfig
from spotifan.core.engine import SpotiFanEngine
from spotifan.hardware.base import FanBackend, FanInfo, ThermalSnapshot
from spotifan.hardware.windows_nbfc import parse_nbfc_status_output


class _StubLaptopBackend(FanBackend):
    """Yalnizca pytest birim testleri icin sahte donanim stub'i (uygulama kodunda yer almaz)."""

    backend_id = "stub_laptop"
    display_name = "Test Laptop EC"

    def __init__(self) -> None:
        self.cpu_temp = 62.0
        self.gpu_temp = 58.0
        self.last_pwm: Dict[str, float] = {}
        self.auto_restored = False
        self._fans = [
            FanInfo("nbfc:0", "CPU Fan [EC]", "Laptop EC (NBFC)", 2600.0, 45.0, 1800.0, 5200.0, True),
            FanInfo("lhm:gpu0", "GPU Fan", "RTX Laptop GPU", 2900.0, 50.0, 1800.0, 5200.0, True),
        ]

    def connect(self) -> None:
        pass

    def list_fans(self) -> List[FanInfo]:
        return [FanInfo(**f.__dict__) for f in self._fans]

    def set_fan_pwm(self, fan_id: str, duty_percent: float) -> None:
        self.last_pwm[fan_id] = duty_percent
        for f in self._fans:
            if f.fan_id == fan_id:
                f.current_pwm = duty_percent
                f.current_rpm = f.min_rpm + (duty_percent / 100.0) * (f.max_rpm - f.min_rpm)

    def restore_all_auto(self) -> None:
        self.auto_restored = True

    def read_thermals(self) -> ThermalSnapshot:
        max_t = max(self.cpu_temp, self.gpu_temp)
        return ThermalSnapshot(self.cpu_temp, self.gpu_temp, max_t, "CPU")


def test_parse_nbfc_status_output_extracts_real_laptop_fans() -> None:
    sample = """
Read-only mode          : False
Selected config name    : Asus ROG Strix G15
Temperature             : 67.5

Fan display name        : CPU fan
Auto control enabled    : True
Critical mode enabled   : False
Current fan speed       : 42.5
Target fan speed        : 42.5

Fan display name        : GPU fan
Auto control enabled    : True
Critical mode enabled   : False
Current fan speed       : 55.0
Target fan speed        : 55.0
"""
    temp_c, fans = parse_nbfc_status_output(sample)
    assert temp_c == 67.5
    assert len(fans) == 2
    assert fans[0].fan_id == "nbfc:0"
    assert "CPU fan" in fans[0].name
    assert fans[0].current_pwm == 42.5
    assert fans[1].fan_id == "nbfc:1"
    assert fans[1].current_pwm == 55.0


def test_engine_drives_real_laptop_fans_in_test_melody_mode() -> None:
    stub = _StubLaptopBackend()
    cfg = AppConfig(play_mode="test_melody", test_melody_name="imperial_march")
    engine = SpotiFanEngine(config=cfg, backend=stub)
    try:
        tel = engine.step_once(now=engine._melody_start_ts + 0.1)
        assert len(tel.fans) == 2
        assert tel.audio.pitch_hz is not None
        assert "nbfc:0" in stub.last_pwm
        assert "lhm:gpu0" in stub.last_pwm
        assert not tel.safety.override_active
    finally:
        engine.shutdown()
        assert stub.auto_restored


def test_engine_thermal_override_forces_100_percent_on_laptop() -> None:
    stub = _StubLaptopBackend()
    cfg = AppConfig(play_mode="test_melody", max_safe_temp_c=85.0)
    engine = SpotiFanEngine(config=cfg, backend=stub)
    try:
        stub.cpu_temp = 89.0
        tel = engine.step_once(now=0.2)
        assert tel.safety.override_active
        assert stub.last_pwm["nbfc:0"] == 100.0
        assert stub.last_pwm["lhm:gpu0"] == 100.0
    finally:
        engine.shutdown()


def test_thermal_load_backend_drops_load_on_thermal_override() -> None:
    from spotifan.hardware.windows_thermal_load import ThermalLoadFanBackend

    backend = ThermalLoadFanBackend()
    backend.connect()
    try:
        backend.set_fan_pwm(backend.FAN_ID, 80.0)
        assert backend.list_fans()[0].current_pwm > 50.0
        backend.on_thermal_override()
        assert backend.list_fans()[0].current_pwm == 0.0
    finally:
        backend.close()
