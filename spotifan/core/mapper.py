"""Muzik frekansini ve enerjisini fan RPM / PWM degerlerine donusturme modulu."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


@dataclass
class FanCalibration:
    """Bir fanin PWM (%) -> RPM kalibrasyon egrisi."""

    min_rpm: float = 800.0
    max_rpm: float = 2400.0
    # Sirali (pwm_percent, rpm) ciftleri
    points: List[Tuple[float, float]] = field(default_factory=list)

    @classmethod
    def from_raw_points(
        cls,
        raw_points: Sequence[Sequence[float]],
        fallback_min_rpm: float = 800.0,
        fallback_max_rpm: float = 2400.0,
    ) -> "FanCalibration":
        cleaned: List[Tuple[float, float]] = []
        for item in raw_points:
            if len(item) >= 2:
                cleaned.append((float(item[0]), float(item[1])))
        cleaned.sort(key=lambda pair: pair[0])
        if len(cleaned) >= 2:
            rpms = [p[1] for p in cleaned]
            return cls(min_rpm=min(rpms), max_rpm=max(rpms), points=cleaned)
        return cls(min_rpm=fallback_min_rpm, max_rpm=fallback_max_rpm, points=[])

    def rpm_to_pwm(self, target_rpm: float, min_pwm: float = 25.0, max_pwm: float = 100.0) -> float:
        """Hedef RPM degerini kalibrasyon egrisine gore PWM (%) degerine cevirir."""
        if len(self.points) >= 2:
            # Monoton artan RPM bolgesi uzerinde ters lineer enterpolasyon
            if target_rpm <= self.points[0][1]:
                pwm = self.points[0][0]
            elif target_rpm >= self.points[-1][1]:
                pwm = self.points[-1][0]
            else:
                pwm = min_pwm
                for (p0, r0), (p1, r1) in zip(self.points, self.points[1:]):
                    if r0 <= target_rpm <= r1 and r1 > r0:
                        t = (target_rpm - r0) / (r1 - r0)
                        pwm = p0 + t * (p1 - p0)
                        break
            return float(max(min_pwm, min(max_pwm, pwm)))

        # Kalibrasyon yoksa min_rpm..max_rpm arasinda lineer esleme
        if self.max_rpm <= self.min_rpm:
            return min_pwm
        ratio = (target_rpm - self.min_rpm) / (self.max_rpm - self.min_rpm)
        ratio = max(0.0, min(1.0, ratio))
        return float(min_pwm + ratio * (max_pwm - min_pwm))

    def pwm_to_rpm(self, pwm: float) -> float:
        """PWM (%) degerinden tahmini RPM dondurur."""
        if len(self.points) >= 2:
            if pwm <= self.points[0][0]:
                return self.points[0][1]
            if pwm >= self.points[-1][0]:
                return self.points[-1][1]
            for (p0, r0), (p1, r1) in zip(self.points, self.points[1:]):
                if p0 <= pwm <= p1 and p1 > p0:
                    t = (pwm - p0) / (p1 - p0)
                    return r0 + t * (r1 - r0)
        ratio = max(0.0, min(1.0, pwm / 100.0))
        return self.min_rpm + ratio * (self.max_rpm - self.min_rpm)


def blade_pass_freq_hz(rpm: float, blade_count: int) -> float:
    """Fanin kanat gecis frekansini (Hz) hesaplar: f = (RPM * N_blades) / 60."""
    return (max(0.0, rpm) * max(1, blade_count)) / 60.0


def freq_to_target_rpm(
    freq_hz: float,
    blade_count: int,
    min_rpm: float,
    max_rpm: float,
) -> float:
    """Muzik frekansini fanin calabilecegi RPM araligina oktav katlayarak esler.

    Fanlarin fiziksel hiz araligi dar oldugu icin, cok yuksek veya cok dusuk
    notalar 2x / 0.5x oktav katlama ile fanin [min_rpm, max_rpm] araligina getirilir.
    """
    if freq_hz <= 0 or blade_count <= 0:
        return min_rpm

    f_min = blade_pass_freq_hz(min_rpm, blade_count)
    f_max = blade_pass_freq_hz(max_rpm, blade_count)
    if f_max <= f_min or f_min <= 0:
        return min_rpm

    folded = freq_hz
    # Cok yuksekse oktav dusur
    for _ in range(12):
        if folded > f_max and (folded * 0.5) >= f_min * 0.75:
            folded *= 0.5
        else:
            break
    # Cok dusukse oktav yukselt
    for _ in range(12):
        if folded < f_min and (folded * 2.0) <= f_max * 1.25:
            folded *= 2.0
        else:
            break

    target_rpm = (folded * 60.0) / blade_count
    return float(max(min_rpm, min(max_rpm, target_rpm)))


class FanNoteMapper:
    """Ses ozelliklerini her fan icin yumusatilmis PWM (%) komutlarina cevirir."""

    def __init__(self, smoothing_alpha: float = 0.45) -> None:
        self.smoothing_alpha = max(0.05, min(1.0, smoothing_alpha))
        self._last_pwm: Dict[str, float] = {}

    def reset(self) -> None:
        self._last_pwm.clear()

    def _smooth(self, fan_id: str, target_pwm: float) -> float:
        prev = self._last_pwm.get(fan_id, target_pwm)
        smoothed = prev + self.smoothing_alpha * (target_pwm - prev)
        self._last_pwm[fan_id] = smoothed
        return smoothed

    def map_pitch_to_pwm(
        self,
        fan_id: str,
        pitch_hz: Optional[float],
        calibration: FanCalibration,
        blade_count: int = 7,
        min_pwm: float = 25.0,
        max_pwm: float = 100.0,
        idle_pwm: Optional[float] = None,
    ) -> Tuple[float, float]:
        """Perdeyi (Hz) -> (target_rpm, smoothed_pwm) degerine donusturur."""
        if pitch_hz is None or pitch_hz <= 0:
            rest_pwm = min_pwm if idle_pwm is None else max(min_pwm, min(max_pwm, idle_pwm))
            smoothed = self._smooth(fan_id, rest_pwm)
            return calibration.pwm_to_rpm(smoothed), smoothed

        target_rpm = freq_to_target_rpm(
            freq_hz=pitch_hz,
            blade_count=blade_count,
            min_rpm=calibration.min_rpm,
            max_rpm=calibration.max_rpm,
        )
        raw_pwm = calibration.rpm_to_pwm(target_rpm, min_pwm=min_pwm, max_pwm=max_pwm)
        smoothed = self._smooth(fan_id, raw_pwm)
        return target_rpm, smoothed

    def map_energy_to_pwm(
        self,
        fan_id: str,
        energy: float,
        beat: bool,
        min_pwm: float = 25.0,
        max_pwm: float = 100.0,
    ) -> float:
        """Bas/ritim enerjisini (0..1) PWM (%) degerine donusturur."""
        clamped = max(0.0, min(1.0, energy))
        boost = 0.22 if beat else 0.0
        level = min(1.0, clamped + boost)
        raw_pwm = min_pwm + level * (max_pwm - min_pwm)
        return self._smooth(fan_id, raw_pwm)
