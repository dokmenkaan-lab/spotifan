"""Windows WASAPI Loopback ile Spotify sesini gercek zamanli yakalama modulu."""

from __future__ import annotations

import logging
import sys
import threading
from collections import deque
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)


class LoopbackAudioCapture:
    """Sistem cikis sesini (Spotify dahil) WASAPI loopback ile yakalar.

    Windows'ta `pyaudiowpatch` kullanarak hicbir sanal ses kablosu veya Spotify API
    anahtari gerekmeden hoparlore giden sesi dogrudan yakalar.
    """

    def __init__(self, sample_rate: int = 44100, block_size: int = 2048) -> None:
        self.sample_rate = sample_rate
        self.block_size = block_size
        self._buffer: deque[np.ndarray] = deque(maxlen=8)
        self._lock = threading.Lock()
        self._running = False
        self._stream = None
        self._pa = None
        self.device_name: str = "Kullanilamiyor"
        self.last_error: Optional[str] = None

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> bool:
        """Loopback ses yakalamayi baslatir. Basarisizsa False dondurur."""
        if self._running:
            return True

        self.last_error = None
        if sys.platform != "win32":
            self.last_error = (
                "Canli WASAPI loopback ses yakalama Windows icin tasarlanmistir. "
                "Bu sistemde Test Melodisi veya Simulasyon modunu kullanabilirsiniz."
            )
            return False

        try:
            import pyaudiowpatch as pyaudio  # type: ignore
        except ImportError:
            self.last_error = (
                "pyaudiowpatch kurulu degil. Kurmak icin: pip install pyaudiowpatch"
            )
            return False

        try:
            self._pa = pyaudio.PyAudio()
            wasapi_info = self._pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_speakers = self._pa.get_device_info_by_index(
                wasapi_info["defaultOutputDevice"]
            )
            if not default_speakers.get("isLoopbackDevice", False):
                loopback_device = None
                for dev in self._pa.get_loopback_device_info_generator():
                    if default_speakers["name"] in dev["name"]:
                        loopback_device = dev
                        break
                if loopback_device is None:
                    raise RuntimeError("Varsayilan hoparlor icin WASAPI loopback aygiti bulunamadi.")
                default_speakers = loopback_device

            self.device_name = str(default_speakers["name"])
            self.sample_rate = int(default_speakers["defaultSampleRate"])
            channels = max(1, int(default_speakers["maxInputChannels"]))

            def _callback(in_data, frame_count, time_info, status_flags):
                audio = np.frombuffer(in_data, dtype=np.float32)
                if channels > 1:
                    audio = audio.reshape(-1, channels).mean(axis=1)
                with self._lock:
                    self._buffer.append(audio.copy())
                return (None, pyaudio.paContinue)

            self._stream = self._pa.open(
                format=pyaudio.paFloat32,
                channels=channels,
                rate=self.sample_rate,
                frames_per_buffer=self.block_size,
                input=True,
                input_device_index=int(default_speakers["index"]),
                stream_callback=_callback,
            )
            self._stream.start_stream()
            self._running = True
            return True
        except Exception as exc:
            self.last_error = f"WASAPI loopback baslatilamadi: {exc}"
            logger.warning(self.last_error)
            self.stop()
            return False

    def read_latest(self) -> Optional[np.ndarray]:
        """En son yakalanan mono ses blogunu dondurur."""
        with self._lock:
            if not self._buffer:
                return None
            # Son birkac blogu birlestirerek YIN icin yeterli pencere (en az 2048 ornek) sagla
            chunks = list(self._buffer)
            self._buffer.clear()
        combined = np.concatenate(chunks)
        if combined.size > self.block_size * 2:
            combined = combined[-(self.block_size * 2) :]
        return combined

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
