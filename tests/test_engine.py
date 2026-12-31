"""Simulasyon arka ucu ve motor entegrasyon testleri."""

from __future__ import annotations

from spotifan.config import AppConfig
from spotifan.core.engine import SpotiFanEngine
from spotifan.hardware.simulator import SimulatedFanBackend


def test_simulator_inertia_moves_rpm_toward_target() -> None:
    sim = SimulatedFanBackend()
    sim.connect()
    fans_before = {f.fan_id: f.current_rpm for f in sim.list_fans()}
    sim.set_fan_pwm("sim_cpu", 100.0)
    sim.step_physics(dt=0.5)
    fans_after = {f.fan_id: f.current_rpm for f in sim.list_fans()}
    assert fans_after["sim_cpu"] > fans_before["sim_cpu"]


def test_engine_test_melody_step_drives_fans() -> None:
    cfg = AppConfig(backend="simulator", play_mode="test_melody", test_melody_name="imperial_march")
    engine = SpotiFanEngine(config=cfg)
    try:
        tel = engine.step_once(now=0.1)
        assert tel.backend_id == "simulator"
        assert len(tel.fans) == 3
        assert tel.audio.pitch_hz is not None
        assert len(tel.fan_targets_pwm) == 3
        assert not tel.safety.override_active
    finally:
        engine.shutdown()


def test_engine_emergency_override_forces_100_percent() -> None:
    cfg = AppConfig(backend="simulator", play_mode="test_melody", max_safe_temp_c=75.0)
    engine = SpotiFanEngine(config=cfg)
    try:
        assert isinstance(engine.backend, SimulatedFanBackend)
        engine.backend._cpu_temp = 88.0  # Asiri isinma simulasyonu
        tel = engine.step_once(now=0.2)
        assert tel.safety.override_active
        assert all(pwm == 100.0 for pwm in tel.fan_targets_pwm.values())
    finally:
        engine.shutdown()
