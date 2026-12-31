"""Termal guvenlik koruyucusu testleri."""

from __future__ import annotations

from spotifan.core.safety import ThermalSafetyGuard
from spotifan.hardware.base import ThermalSnapshot


def test_thermal_safety_triggers_and_hysteresis_recovers() -> None:
    guard = ThermalSafetyGuard(max_safe_temp_c=80.0, emergency_temp_c=85.0, cooldown_temp_c=72.0)

    # Normal sicaklik
    st = guard.evaluate(ThermalSnapshot(cpu_temp_c=60.0, max_temp_c=60.0, hottest_sensor="CPU"))
    assert not st.override_active

    # Esik asildi -> koruma aktif
    st = guard.evaluate(ThermalSnapshot(cpu_temp_c=82.0, max_temp_c=82.0, hottest_sensor="CPU"))
    assert st.override_active

    # Histerezis araliginda (76°C > 72°C) -> koruma devam etmeli
    st = guard.evaluate(ThermalSnapshot(cpu_temp_c=76.0, max_temp_c=76.0, hottest_sensor="CPU"))
    assert st.override_active

    # Soguma esiginin altina inince -> normale donmeli
    st = guard.evaluate(ThermalSnapshot(cpu_temp_c=70.0, max_temp_c=70.0, hottest_sensor="CPU"))
    assert not st.override_active
