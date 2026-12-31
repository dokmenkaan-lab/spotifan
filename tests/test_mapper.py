"""Nota -> RPM -> PWM esleme ve kalibrasyon testleri."""

from __future__ import annotations

from spotifan.core.mapper import (
    FanCalibration,
    FanNoteMapper,
    blade_pass_freq_hz,
    freq_to_target_rpm,
)


def test_blade_pass_frequency() -> None:
    # 1200 RPM * 7 blades / 60 = 140 Hz
    assert abs(blade_pass_freq_hz(1200.0, 7) - 140.0) < 1e-6


def test_octave_folding_stays_in_fan_rpm_range() -> None:
    rpm = freq_to_target_rpm(freq_hz=880.0, blade_count=7, min_rpm=800.0, max_rpm=2400.0)
    assert 800.0 <= rpm <= 2400.0

    low_rpm = freq_to_target_rpm(freq_hz=55.0, blade_count=7, min_rpm=800.0, max_rpm=2400.0)
    assert 800.0 <= low_rpm <= 2400.0


def test_calibration_curve_interpolation() -> None:
    calib = FanCalibration.from_raw_points([[30, 900], [60, 1500], [100, 2300]])
    pwm_mid = calib.rpm_to_pwm(1200.0, min_pwm=25.0, max_pwm=100.0)
    assert abs(pwm_mid - 45.0) < 0.5


def test_fan_note_mapper_smoothing_and_bounds() -> None:
    mapper = FanNoteMapper(smoothing_alpha=0.5)
    calib = FanCalibration(min_rpm=800.0, max_rpm=2400.0)
    _, pwm1 = mapper.map_pitch_to_pwm("f1", 440.0, calib, blade_count=7, min_pwm=25.0, max_pwm=95.0)
    assert 25.0 <= pwm1 <= 95.0
    _, pwm2 = mapper.map_pitch_to_pwm("f1", None, calib, blade_count=7, min_pwm=25.0, max_pwm=95.0)
    assert 25.0 <= pwm2 <= pwm1
