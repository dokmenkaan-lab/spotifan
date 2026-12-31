"""Simulasyon modunda fan kanat gecis sesini (hum) canli sentezleyen opsiyonel modul."""

from __future__ import annotations

import threading
from typing import Optional

import numpy as np


class FanAcousticPreview:
    """Fan RPM ve kanat sayisina gore gercekci bir fan ugultusu / tonu sentezler."""

    def __init__(self, sample_rate: int = 44100) -> None:
        self.sample_rate = sample_rate
        self._freq_hz: float = 120.0
        self._volume: float = 0.0
        self._phase: float = 0.0
        self._lock = threading.Lock()
        self._running = False
        self._stream = None
        self._pa = None

    def set_fan_state(self, rpm: float, blade_count: int, active: bool = True) -> None:
        freq = max(35.0, (rpm * max(1, blade_count)) / 60.0)
        vol = min(0.22, max(0.02, (rpm / 3000.0) * 0.18)) if active and rpm > 100 else 0.0
        with self._lock:
            self._freq_hz = freq
            self._volume = vol

    def start(self) -> bool:
        if self._running:
            return True
        try:
            import pyaudiowpatch as pyaudio  # type: ignore
        except ImportError:
            return False

        try:
            self._pa = pyaudio.PyAudio()

            def _callback(in_data, frame_count, time_info, status_flags):
                with self._lock:
                    freq = self._freq_hz
                    vol = self._volume
                t = np.arange(frame_count, dtype=np.float64)
                phases = self._phase + 2.0 * np.pi * freq * t / self.sample_rate
                self._phase = float(phases[-1] % (2.0 * np.pi)) if frame_count > 0 else self._phase
                # Temel kanat frekansi + 2. harmonik + hafif hava akisi gurultusu
                tone = 0.70 * np.sin(phases) + 0.25 * np.sin(2.0 * phases)
                air_noise = np.random.normal(0.0, 0.08, size=frame_count)
                out = (vol * (tone + air_noise)).astype(np.float32)
                return (out.tobytes(), pyaudio.paContinue)

            self._stream = self._pa.open(
                format=pyaudio.paFloat32,
                channels=1,
                rate=self.sample_rate,
                frames_per_buffer=1024,
                output=True,
                stream_callback=_callback,
            )
            self._stream.start_stream()
            self._running = True
            return True
        except Exception:
            self.stop()
            return False

    def stop(self) -> None:
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None
