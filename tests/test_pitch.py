"""YIN perde tespiti ve FFT enerji analizi testleri."""

from __future__ import annotations

import numpy as np

from spotifan.core.pitch import (
    PitchAnalyzer,
    hz_to_midi,
    midi_to_hz,
    midi_to_note_name,
    note_name_to_hz,
)


def _sine(freq: float, sr: int = 44100, n: int = 4096, amp: float = 0.5) -> np.ndarray:
    t = np.arange(n, dtype=np.float64) / sr
    return (amp * np.sin(2.0 * np.pi * freq * t)).astype(np.float32)


def test_note_conversions() -> None:
    assert hz_to_midi(440.0) == 69
    assert abs(midi_to_hz(69) - 440.0) < 1e-6
    assert midi_to_note_name(69) == "A4"
    assert abs(note_name_to_hz("A4") - 440.0) < 1e-6
    assert abs(note_name_to_hz("Bb4") - note_name_to_hz("A#4")) < 1e-6


def test_pitch_analyzer_detects_a4_sine() -> None:
    analyzer = PitchAnalyzer(sample_rate=44100)
    res = analyzer.analyze(_sine(440.0))
    assert res.pitch_hz is not None
    assert abs(res.pitch_hz - 440.0) < 5.0
    assert res.note_name == "A4"
    assert res.pitch_confidence > 0.7


def test_pitch_analyzer_detects_bass_energy() -> None:
    analyzer = PitchAnalyzer(sample_rate=44100)
    bass_sig = _sine(80.0, amp=0.8)
    res = analyzer.analyze(bass_sig)
    assert res.bass_energy > res.treble_energy
    assert res.bass_energy > 0.2


def test_pitch_analyzer_silence_returns_none_pitch() -> None:
    analyzer = PitchAnalyzer(sample_rate=44100)
    res = analyzer.analyze(np.zeros(2048, dtype=np.float32))
    assert res.pitch_hz is None
    assert res.note_name == "--"
