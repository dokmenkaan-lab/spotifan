"""Gercek zamanli ses analizi: YIN perde (pitch) tespiti, FFT bant enerjileri ve ritim."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np


NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


@dataclass
class AudioAnalysis:
    """Tek bir ses penceresinden cikarilan muzik ozellikleri."""

    rms: float = 0.0
    pitch_hz: Optional[float] = None
    pitch_confidence: float = 0.0
    midi_note: Optional[int] = None
    note_name: str = "--"
    bass_energy: float = 0.0     # 20 - 180 Hz (normalize 0..1)
    mid_energy: float = 0.0      # 180 - 1500 Hz (normalize 0..1)
    treble_energy: float = 0.0   # 1500 - 8000 Hz (normalize 0..1)
    beat_detected: bool = False


def hz_to_midi(freq_hz: float) -> int:
    """Frekansi en yakin MIDI nota numarasina cevirir (A4 = 440 Hz = MIDI 69)."""
    if freq_hz <= 0:
        return 0
    return int(round(69.0 + 12.0 * math.log2(freq_hz / 440.0)))


def midi_to_hz(midi_note: float) -> float:
    """MIDI nota numarasini frekansa (Hz) cevirir."""
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


def midi_to_note_name(midi_note: int) -> str:
    """MIDI nota numarasini okunabilir nota adina cevirir (or. 69 -> 'A4')."""
    if midi_note < 0:
        return "--"
    name = NOTE_NAMES[midi_note % 12]
    octave = (midi_note // 12) - 1
    return f"{name}{octave}"


def note_name_to_hz(note: str) -> float:
    """'A4', 'C#5', 'Bb3' gibi nota adini frekansa cevirir."""
    s = note.strip().upper()
    if len(s) < 2:
        raise ValueError(f"Gecersiz nota adi: {note}")

    flat_map = {"DB": "C#", "EB": "D#", "GB": "F#", "AB": "G#", "BB": "A#"}
    if len(s) >= 3 and s[1] in ("#", "B"):
        pitch_cls = s[:2]
        octave_str = s[2:]
        pitch_cls = flat_map.get(pitch_cls, pitch_cls)
    else:
        pitch_cls = s[0]
        octave_str = s[1:]

    if pitch_cls not in NOTE_NAMES:
        raise ValueError(f"Gecersiz nota sinifi: {note}")
    octave = int(octave_str)
    midi = (octave + 1) * 12 + NOTE_NAMES.index(pitch_cls)
    return midi_to_hz(midi)


class PitchAnalyzer:
    """YIN algoritmasi + FFT bant enerjisi + basit bas vurus (beat) dedektoru."""

    def __init__(
        self,
        sample_rate: int = 44100,
        min_freq: float = 65.0,
        max_freq: float = 1200.0,
        yin_threshold: float = 0.20,
        silence_rms: float = 0.008,
    ) -> None:
        self.sample_rate = sample_rate
        self.min_freq = min_freq
        self.max_freq = max_freq
        self.yin_threshold = yin_threshold
        self.silence_rms = silence_rms
        self._bass_history: list[float] = []

    def analyze(self, samples: np.ndarray, sensitivity: float = 1.0) -> AudioAnalysis:
        """Mono float32 (-1..1) ses blogunu analiz eder."""
        if samples.size == 0:
            return AudioAnalysis()

        mono = np.asarray(samples, dtype=np.float64)
        if mono.ndim > 1:
            mono = mono.mean(axis=1)

        mono = mono - np.mean(mono)
        rms = float(np.sqrt(np.mean(mono * mono)))
        scaled_rms = min(1.0, rms * sensitivity * 3.5)

        # FFT ile frekans bant enerjileri
        n = mono.size
        window = np.hanning(n)
        spectrum = np.abs(np.fft.rfft(mono * window))
        freqs = np.fft.rfftfreq(n, d=1.0 / self.sample_rate)
        norm_factor = max(n * 0.25, 1.0)

        bass_mask = (freqs >= 20.0) & (freqs < 180.0)
        mid_mask = (freqs >= 180.0) & (freqs < 1500.0)
        treble_mask = (freqs >= 1500.0) & (freqs <= 8000.0)

        bass_raw = float(np.mean(spectrum[bass_mask]) / norm_factor) if np.any(bass_mask) else 0.0
        mid_raw = float(np.mean(spectrum[mid_mask]) / norm_factor) if np.any(mid_mask) else 0.0
        treble_raw = float(np.mean(spectrum[treble_mask]) / norm_factor) if np.any(treble_mask) else 0.0

        bass_energy = min(1.0, bass_raw * sensitivity * 12.0)
        mid_energy = min(1.0, mid_raw * sensitivity * 18.0)
        treble_energy = min(1.0, treble_raw * sensitivity * 30.0)

        # Basit hareketli ortalamaya gore bas vurus (beat) tespiti
        self._bass_history.append(bass_energy)
        if len(self._bass_history) > 25:
            self._bass_history.pop(0)
        avg_bass = sum(self._bass_history) / len(self._bass_history)
        beat_detected = bass_energy > max(0.18, avg_bass * 1.35)

        if rms < self.silence_rms:
            return AudioAnalysis(
                rms=scaled_rms,
                bass_energy=bass_energy,
                mid_energy=mid_energy,
                treble_energy=treble_energy,
                beat_detected=False,
            )

        pitch_hz, confidence = self._detect_pitch_yin(mono)
        midi_note: Optional[int] = None
        note_name = "--"
        if pitch_hz is not None:
            midi_note = hz_to_midi(pitch_hz)
            note_name = midi_to_note_name(midi_note)

        return AudioAnalysis(
            rms=scaled_rms,
            pitch_hz=pitch_hz,
            pitch_confidence=confidence,
            midi_note=midi_note,
            note_name=note_name,
            bass_energy=bass_energy,
            mid_energy=mid_energy,
            treble_energy=treble_energy,
            beat_detected=beat_detected,
        )

    def _detect_pitch_yin(self, signal: np.ndarray) -> tuple[Optional[float], float]:
        """FFT-hizlandirilmis YIN temel frekans (F0) tespiti."""
        n = signal.size
        tau_min = max(2, int(self.sample_rate / self.max_freq))
        tau_max = min(n // 2, int(self.sample_rate / self.min_freq))
        if tau_max <= tau_min + 2:
            return None, 0.0

        # Otokorelasyon FFT ile O(N log N)
        fft_len = 1 << (2 * n - 1).bit_length()
        sig_fft = np.fft.rfft(signal, n=fft_len)
        acf = np.fft.irfft(sig_fft * np.conj(sig_fft), n=fft_len)[: tau_max + 1]

        # YIN fark fonksiyonu d(tau) = sum((x[j] - x[j+tau])^2)
        sq = signal * signal
        cum_sq = np.concatenate(([0.0], np.cumsum(sq)))
        w = n - tau_max
        energy_0 = cum_sq[w]
        taus = np.arange(0, tau_max + 1)
        energy_tau = cum_sq[w + taus] - cum_sq[taus]
        # Kisa pencere icin acf yeniden hesaplama yerine yaklasik tam pencere farki:
        total_energy = float(cum_sq[n])
        diff = np.maximum(0.0, 2.0 * total_energy - 2.0 * acf)
        # Daha dogru sinir enerjisi duzeltmesi
        diff_exact = np.maximum(0.0, (cum_sq[n - taus] + (total_energy - cum_sq[taus])) - 2.0 * acf)
        diff = diff_exact
        diff[0] = 0.0

        # Kumulatif ortalama normalize fark fonksiyonu (CMNDF)
        cmndf = np.ones_like(diff)
        running_sum = np.cumsum(diff[1:])
        valid = running_sum > 1e-12
        idx = np.arange(1, tau_max + 1)
        cmndf[1:] = np.where(valid, diff[1:] * idx / np.where(valid, running_sum, 1.0), 1.0)

        # Esik altindaki ilk yerel minimumu bul
        search = cmndf[tau_min:tau_max]
        below = np.where(search < self.yin_threshold)[0]
        if below.size > 0:
            tau = tau_min + int(below[0])
            while tau + 1 < tau_max and cmndf[tau + 1] < cmndf[tau]:
                tau += 1
        else:
            best_rel = int(np.argmin(search))
            tau = tau_min + best_rel
            if cmndf[tau] > 0.45:
                return None, float(max(0.0, 1.0 - cmndf[tau]))

        # Parabolik enterpolasyon ile alt-ornek hassasiyeti
        if 0 < tau < tau_max:
            y0, y1, y2 = cmndf[tau - 1], cmndf[tau], cmndf[tau + 1]
            denom = 2.0 * (y0 - 2.0 * y1 + y2)
            if abs(denom) > 1e-12:
                delta = (y0 - y2) / denom
                tau_refined = tau + float(np.clip(delta, -0.5, 0.5))
            else:
                tau_refined = float(tau)
        else:
            tau_refined = float(tau)

        if tau_refined <= 0:
            return None, 0.0

        freq = self.sample_rate / tau_refined
        confidence = float(np.clip(1.0 - cmndf[tau], 0.0, 1.0))
        if not (self.min_freq <= freq <= self.max_freq):
            return None, 0.0
        return freq, confidence
