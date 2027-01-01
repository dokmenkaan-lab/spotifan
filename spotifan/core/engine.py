"""SpotiFan gercek zamanli kontrol motoru: Spotify/WASAPI -> DSP -> guvenlik -> laptop fan PWM."""

from __future__ import annotations

import atexit
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from spotifan.audio.loopback import LoopbackAudioCapture
from spotifan.config import AppConfig, FanSettings
from spotifan.core.mapper import FanCalibration, FanNoteMapper, blade_pass_freq_hz
from spotifan.core.melodies import BUILT_IN_MELODIES
from spotifan.core.pitch import AudioAnalysis, PitchAnalyzer
from spotifan.core.safety import SafetyStatus, ThermalSafetyGuard
from spotifan.hardware.base import FanBackend, FanInfo, ThermalSnapshot
from spotifan.hardware.laptop_info import LaptopDiagnostics, collect_laptop_diagnostics
from spotifan.hardware.laptop_manager import LaptopFanManager
from spotifan.spotify.web_api import SpotifyWebApiClient
from spotifan.spotify.windows_media import TrackInfo, WindowsSpotifyBridge

logger = logging.getLogger(__name__)


@dataclass
class EngineTelemetry:
    """Masaustu arayuzunun ekranda gosterecegi anlik durum paketi."""

    running: bool = False
    calibrating: bool = False
    calibration_progress: float = 0.0
    backend_name: str = "Taranmadi"
    status_message: str = "Hazir"
    probe_errors: List[str] = field(default_factory=list)
    diagnostics: LaptopDiagnostics = field(default_factory=LaptopDiagnostics)
    track: TrackInfo = field(default_factory=TrackInfo)
    audio: AudioAnalysis = field(default_factory=AudioAnalysis)
    thermals: ThermalSnapshot = field(default_factory=ThermalSnapshot)
    safety: SafetyStatus = field(default_factory=SafetyStatus)
    fans: List[FanInfo] = field(default_factory=list)
    fan_targets_pwm: Dict[str, float] = field(default_factory=dict)
    fan_blade_freqs: Dict[str, float] = field(default_factory=dict)


class SpotiFanEngine:
    """Yalnizca gercek laptop donanim fanlarini yoneten kontrol motoru."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        backend: Optional[FanBackend] = None,
    ) -> None:
        self.config = config or AppConfig.load()
        self.backend: FanBackend = backend or LaptopFanManager(lhm_dll_path=self.config.lhm_dll_path)
        self.audio_capture = LoopbackAudioCapture()
        self.pitch_analyzer = PitchAnalyzer(sample_rate=self.audio_capture.sample_rate)
        self.mapper = FanNoteMapper(smoothing_alpha=self.config.smoothing_alpha)
        self.safety = ThermalSafetyGuard(
            max_safe_temp_c=self.config.max_safe_temp_c,
            emergency_temp_c=self.config.emergency_temp_c,
            cooldown_temp_c=self.config.cooldown_temp_c,
        )
        self.windows_spotify = WindowsSpotifyBridge()
        self.web_spotify = SpotifyWebApiClient()

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._playing = False
        self._calibrating = False
        self._calibration_progress = 0.0
        self._melody_start_ts = time.monotonic()
        self._last_track_poll = 0.0
        self._telemetry = EngineTelemetry()

        self.rescan_hardware()
        atexit.register(self.shutdown)

    # ------------------------------------------------------------------
    # Gercek donanim tarama
    # ------------------------------------------------------------------
    def rescan_hardware(self) -> List[FanInfo]:
        """Gercek laptop fanlarini (NBFC + LHM / hwmon) bastan tarar."""
        was_playing = self._playing
        if was_playing:
            self.stop_playing()

        diagnostics = collect_laptop_diagnostics(self.config.lhm_dll_path)
        probe_errors: List[str] = []

        try:
            self.backend.connect()
        except Exception as exc:
            probe_errors.append(str(exc))

        if isinstance(self.backend, LaptopFanManager):
            probe_errors.extend(self.backend.probe_errors)

        fans = self.backend.list_fans()
        thermals = self.backend.read_thermals()
        self._ensure_fan_configs(fans)

        if fans:
            status = f"{len(fans)} gercek fan algilandi ({self.backend.display_name})."
        else:
            status = "Kontrol edilebilir gercek laptop fani bulunamadi."

        with self._lock:
            self._telemetry.diagnostics = diagnostics
            self._telemetry.backend_name = self.backend.display_name
            self._telemetry.probe_errors = probe_errors
            self._telemetry.fans = fans
            self._telemetry.thermals = thermals
            self._telemetry.status_message = status

        if was_playing and fans:
            self.start_playing()
        return fans

    def enable_thermal_fallback(self, enabled: bool = True) -> List[FanInfo]:
        """EC kilitli laptoplarda kontrollu CPU yukuyle gercek fani surme modunu acar."""
        if isinstance(self.backend, LaptopFanManager):
            self.backend.thermal_fallback_enabled = enabled
        return self.rescan_hardware()

    def _ensure_fan_configs(self, fans: List[FanInfo]) -> None:
        roles = ("melody", "bass", "treble")
        for idx, fan in enumerate(fans):
            self.config.get_fan_settings(fan.fan_id, default_role=roles[idx % len(roles)])

    # ------------------------------------------------------------------
    # Calma dongusu
    # ------------------------------------------------------------------
    def start_playing(self) -> bool:
        if self._playing:
            return True

        fans = self.backend.list_fans()
        if not fans:
            self._set_status("Baslatilamadi: once gercek bir laptop fani algilanmali.")
            return False

        self._playing = True
        self._melody_start_ts = time.monotonic()
        self.mapper.reset()
        self._stop_event.clear()

        if self.config.play_mode != "test_melody":
            ok = self.audio_capture.start()
            if ok:
                self.pitch_analyzer.sample_rate = self.audio_capture.sample_rate
                self._set_status(f"Ses yakalaniyor: {self.audio_capture.device_name}")
            else:
                self._set_status(
                    self.audio_capture.last_error or "WASAPI loopback baslatilamadi."
                )
        else:
            melody = BUILT_IN_MELODIES.get(self.config.test_melody_name)
            title = melody.title if melody else self.config.test_melody_name
            self._set_status(f"Test melodisi: {title}")

        self._worker_thread = threading.Thread(target=self._run_loop, name="SpotiFanLoop", daemon=True)
        self._worker_thread.start()
        return True

    def stop_playing(self) -> None:
        self._playing = False
        self._stop_event.set()
        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.5)
        self._worker_thread = None
        self.audio_capture.stop()
        self.backend.restore_all_auto()
        with self._lock:
            self._telemetry.running = False
            self._telemetry.status_message = "Durduruldu. Fanlar otomatik BIOS/EC kontrolune alindi."

    def emergency_restore_auto(self) -> None:
        """Hemen durdurur ve tum laptop fanlarini otomatik EC/BIOS kontrolune geri verir."""
        self.stop_playing()
        self.backend.restore_all_auto()
        self._set_status("Tum fanlar otomatik EC/BIOS kontrolune geri alindi.")

    def set_play_mode(self, mode: str) -> None:
        self.config.play_mode = mode
        self._melody_start_ts = time.monotonic()
        if self._playing:
            if mode == "test_melody":
                self.audio_capture.stop()
                melody = BUILT_IN_MELODIES.get(self.config.test_melody_name)
                self._set_status(f"Test melodisi: {melody.title if melody else mode}")
            else:
                if not self.audio_capture.is_running:
                    ok = self.audio_capture.start()
                    if ok:
                        self.pitch_analyzer.sample_rate = self.audio_capture.sample_rate
                        self._set_status(f"Ses yakalaniyor: {self.audio_capture.device_name}")
                    else:
                        self._set_status(self.audio_capture.last_error or "Ses yakalanamadi.")

    # ------------------------------------------------------------------
    # Spotify kontrolleri
    # ------------------------------------------------------------------
    def spotify_play_pause(self) -> None:
        if not self.web_spotify.play_pause():
            self.windows_spotify.play_pause()

    def spotify_next(self) -> None:
        if not self.web_spotify.next_track():
            self.windows_spotify.next_track()

    def spotify_previous(self) -> None:
        if not self.web_spotify.previous_track():
            self.windows_spotify.previous_track()

    def _poll_track(self) -> TrackInfo:
        if self.config.play_mode == "test_melody":
            melody = BUILT_IN_MELODIES.get(self.config.test_melody_name)
            return TrackInfo(
                title=melody.title if melody else "Test Melodisi",
                artist="Dahili Test",
                is_playing=self._playing,
                source="test_melody",
            )
        web_track = self.web_spotify.get_current_track()
        if web_track is not None:
            return web_track
        return self.windows_spotify.get_current_track()

    # ------------------------------------------------------------------
    # Gercek fan kalibrasyonu
    # ------------------------------------------------------------------
    def start_calibration(self) -> None:
        """Algilanan gercek fanlari %30 -> %100 arasi tarayarak PWM-RPM egrisi cikarir."""
        if self._calibrating:
            return
        fans = self.backend.list_fans()
        if not fans:
            self._set_status("Kalibrasyon icin gercek fan bulunamadi.")
            return
        self.stop_playing()
        self._calibrating = True
        self._calibration_progress = 0.0
        threading.Thread(target=self._calibrate_worker, name="SpotiFanCalibrate", daemon=True).start()

    def _calibrate_worker(self) -> None:
        steps = [30.0, 45.0, 60.0, 75.0, 90.0, 100.0]
        settle_sec = 2.0
        try:
            fans = self.backend.list_fans()
            recorded: Dict[str, List[List[float]]] = {f.fan_id: [] for f in fans}
            self._set_status("Kalibrasyon suruyor (%30 -> %100)...")

            for idx, pwm in enumerate(steps):
                for fan in fans:
                    fcfg = self.config.get_fan_settings(fan.fan_id)
                    if fcfg.enabled:
                        self.backend.set_fan_pwm(fan.fan_id, pwm)
                time.sleep(settle_sec)
                measured = self.backend.list_fans()
                for fan in measured:
                    if fan.fan_id in recorded:
                        recorded[fan.fan_id].append([pwm, round(fan.current_rpm, 1)])
                with self._lock:
                    self._calibration_progress = (idx + 1) / len(steps)
                    self._telemetry.calibrating = True
                    self._telemetry.calibration_progress = self._calibration_progress
                    self._telemetry.fans = measured

            for fid, pts in recorded.items():
                fcfg = self.config.get_fan_settings(fid)
                fcfg.calibration_points = pts
            self.config.save()
            self._set_status("Fan kalibrasyonu tamamlandi ve kaydedildi.")
        finally:
            self.backend.restore_all_auto()
            self._calibrating = False
            with self._lock:
                self._telemetry.calibrating = False
                self._telemetry.calibration_progress = 0.0

    # ------------------------------------------------------------------
    # Ana gercek zamanli adim
    # ------------------------------------------------------------------
    def step_once(self, now: Optional[float] = None) -> EngineTelemetry:
        now = time.monotonic() if now is None else now
        self.mapper.smoothing_alpha = self.config.smoothing_alpha
        self.safety.update_thresholds(
            max_safe_temp_c=self.config.max_safe_temp_c,
            emergency_temp_c=self.config.emergency_temp_c,
            cooldown_temp_c=self.config.cooldown_temp_c,
        )

        thermals = self.backend.read_thermals()
        safety_status = self.safety.evaluate(thermals)
        fans = self.backend.list_fans()

        if now - self._last_track_poll >= 1.0:
            track = self._poll_track()
            self._last_track_poll = now
        else:
            with self._lock:
                track = self._telemetry.track

        if self.config.play_mode == "test_melody":
            melody = BUILT_IN_MELODIES.get(
                self.config.test_melody_name,
                next(iter(BUILT_IN_MELODIES.values())),
            )
            freq, note_name = melody.note_at(now - self._melody_start_ts)
            analysis = AudioAnalysis(
                rms=0.75 if freq is not None else 0.05,
                pitch_hz=freq,
                pitch_confidence=1.0 if freq is not None else 0.0,
                note_name=note_name,
                bass_energy=0.65 if freq is not None else 0.05,
                mid_energy=0.70 if freq is not None else 0.05,
                treble_energy=0.50 if freq is not None else 0.05,
                beat_detected=freq is not None,
            )
        else:
            samples = self.audio_capture.read_latest()
            if samples is not None and samples.size > 0:
                analysis = self.pitch_analyzer.analyze(
                    samples, sensitivity=self.config.audio_sensitivity
                )
            else:
                analysis = AudioAnalysis()

        targets_pwm: Dict[str, float] = {}
        blade_freqs: Dict[str, float] = {}

        if safety_status.override_active:
            self.backend.on_thermal_override()
            for fan in fans:
                targets_pwm[fan.fan_id] = 0.0 if fan.fan_id == "laptop_thermal_fan" else 100.0
                fcfg = self.config.get_fan_settings(fan.fan_id)
                blade_freqs[fan.fan_id] = blade_pass_freq_hz(fan.current_rpm, fcfg.blade_count)
        else:
            for idx, fan in enumerate(fans):
                fcfg = self.config.get_fan_settings(fan.fan_id)
                blade_freqs[fan.fan_id] = blade_pass_freq_hz(fan.current_rpm, fcfg.blade_count)
                if not fcfg.enabled or not fan.controllable:
                    continue

                calib = FanCalibration.from_raw_points(
                    fcfg.calibration_points,
                    fallback_min_rpm=fan.min_rpm,
                    fallback_max_rpm=fan.max_rpm,
                )
                pwm = self._compute_fan_pwm(fan, fcfg, calib, analysis, idx)
                self.backend.set_fan_pwm(fan.fan_id, pwm)
                targets_pwm[fan.fan_id] = pwm

        with self._lock:
            self._telemetry.running = self._playing
            self._telemetry.track = track
            self._telemetry.audio = analysis
            self._telemetry.thermals = thermals
            self._telemetry.safety = safety_status
            self._telemetry.fans = fans
            self._telemetry.fan_targets_pwm = targets_pwm
            self._telemetry.fan_blade_freqs = blade_freqs
            return self._snapshot_locked()

    def _compute_fan_pwm(
        self,
        fan: FanInfo,
        fcfg: FanSettings,
        calib: FanCalibration,
        analysis: AudioAnalysis,
        fan_index: int,
    ) -> float:
        mode = self.config.play_mode
        if mode in ("melody", "test_melody"):
            _, pwm = self.mapper.map_pitch_to_pwm(
                fan_id=fan.fan_id,
                pitch_hz=analysis.pitch_hz,
                calibration=calib,
                blade_count=fcfg.blade_count,
                min_pwm=fcfg.min_pwm,
                max_pwm=fcfg.max_pwm,
            )
            return pwm

        if mode == "rhythm":
            return self.mapper.map_energy_to_pwm(
                fan_id=fan.fan_id,
                energy=analysis.bass_energy,
                beat=analysis.beat_detected,
                min_pwm=fcfg.min_pwm,
                max_pwm=fcfg.max_pwm,
            )

        role = fcfg.role
        if role == "bass":
            return self.mapper.map_energy_to_pwm(
                fan_id=fan.fan_id,
                energy=analysis.bass_energy,
                beat=analysis.beat_detected,
                min_pwm=fcfg.min_pwm,
                max_pwm=fcfg.max_pwm,
            )
        if role == "treble":
            return self.mapper.map_energy_to_pwm(
                fan_id=fan.fan_id,
                energy=analysis.treble_energy,
                beat=False,
                min_pwm=fcfg.min_pwm,
                max_pwm=fcfg.max_pwm,
            )
        _, pwm = self.mapper.map_pitch_to_pwm(
            fan_id=fan.fan_id,
            pitch_hz=analysis.pitch_hz,
            calibration=calib,
            blade_count=fcfg.blade_count,
            min_pwm=fcfg.min_pwm,
            max_pwm=fcfg.max_pwm,
        )
        return pwm

    def _run_loop(self) -> None:
        period = 1.0 / max(5.0, min(60.0, self.config.update_hz))
        while not self._stop_event.is_set():
            t0 = time.monotonic()
            try:
                self.step_once(now=t0)
            except Exception as exc:
                logger.exception("Kontrol dongusu hatasi: %s", exc)
            elapsed = time.monotonic() - t0
            sleep_for = max(0.005, period - elapsed)
            self._stop_event.wait(timeout=sleep_for)

    def _snapshot_locked(self) -> EngineTelemetry:
        return EngineTelemetry(
            running=self._telemetry.running,
            calibrating=self._telemetry.calibrating,
            calibration_progress=self._telemetry.calibration_progress,
            backend_name=self._telemetry.backend_name,
            status_message=self._telemetry.status_message,
            probe_errors=list(self._telemetry.probe_errors),
            diagnostics=self._telemetry.diagnostics,
            track=self._telemetry.track,
            audio=self._telemetry.audio,
            thermals=self._telemetry.thermals,
            safety=self._telemetry.safety,
            fans=list(self._telemetry.fans),
            fan_targets_pwm=dict(self._telemetry.fan_targets_pwm),
            fan_blade_freqs=dict(self._telemetry.fan_blade_freqs),
        )

    def get_telemetry(self) -> EngineTelemetry:
        if not self._playing and not self._calibrating:
            thermals = self.backend.read_thermals()
            fans = self.backend.list_fans()
            safety = self.safety.evaluate(thermals)
            track = self._poll_track() if (time.monotonic() - self._last_track_poll >= 1.5) else None
            with self._lock:
                self._telemetry.thermals = thermals
                self._telemetry.fans = fans
                self._telemetry.safety = safety
                if track is not None:
                    self._telemetry.track = track
                    self._last_track_poll = time.monotonic()

        with self._lock:
            return self._snapshot_locked()

    def _set_status(self, message: str) -> None:
        with self._lock:
            self._telemetry.status_message = message

    def shutdown(self) -> None:
        try:
            self.stop_playing()
        except Exception:
            pass
        try:
            self.backend.close()
        except Exception:
            pass
        try:
            self.config.save()
        except Exception:
            pass
