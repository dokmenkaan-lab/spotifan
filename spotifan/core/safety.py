"""Termal guvenlik koruyucusu: CPU/GPU asiri isinmasinda aninda %100 fan / otomatik mod."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from spotifan.hardware.base import ThermalSnapshot


@dataclass
class SafetyStatus:
    """Guvenlik durum ozeti."""

    override_active: bool = False
    reason: str = "Normal"
    max_temp_c: Optional[float] = None
    hottest_sensor: str = "Bilinmiyor"


class ThermalSafetyGuard:
    """Sicaklik esiklerini izler ve histerezis ile guvenli sogutma saglar."""

    def __init__(
        self,
        max_safe_temp_c: float = 80.0,
        emergency_temp_c: float = 85.0,
        cooldown_temp_c: float = 72.0,
    ) -> None:
        self.max_safe_temp_c = max_safe_temp_c
        self.emergency_temp_c = emergency_temp_c
        self.cooldown_temp_c = cooldown_temp_c
        self._override_active = False
        self._reason = "Normal"

    @property
    def is_override_active(self) -> bool:
        return self._override_active

    def update_thresholds(
        self,
        max_safe_temp_c: float,
        emergency_temp_c: Optional[float] = None,
        cooldown_temp_c: Optional[float] = None,
    ) -> None:
        self.max_safe_temp_c = max(55.0, min(95.0, max_safe_temp_c))
        self.emergency_temp_c = (
            emergency_temp_c if emergency_temp_c is not None else min(98.0, self.max_safe_temp_c + 5.0)
        )
        self.cooldown_temp_c = (
            cooldown_temp_c if cooldown_temp_c is not None else max(45.0, self.max_safe_temp_c - 8.0)
        )

    def evaluate(self, snapshot: ThermalSnapshot) -> SafetyStatus:
        """Anlik sicakliga gore guvenlik korumasinin devreye girip girmeyecegini belirler."""
        temp = snapshot.max_temp_c
        if temp is None:
            return SafetyStatus(
                override_active=self._override_active,
                reason=self._reason,
                max_temp_c=None,
                hottest_sensor=snapshot.hottest_sensor,
            )

        if temp >= self.emergency_temp_c:
            self._override_active = True
            self._reason = (
                f"ACIL SOGUTMA! {snapshot.hottest_sensor} {temp:.1f}°C >= {self.emergency_temp_c:.0f}°C"
            )
        elif temp >= self.max_safe_temp_c:
            self._override_active = True
            self._reason = (
                f"Sicaklik koruma aktif ({temp:.1f}°C >= {self.max_safe_temp_c:.0f}°C)"
            )
        elif self._override_active and temp <= self.cooldown_temp_c:
            self._override_active = False
            self._reason = "Normal"

        return SafetyStatus(
            override_active=self._override_active,
            reason=self._reason,
            max_temp_c=temp,
            hottest_sensor=snapshot.hottest_sensor,
        )

    def force_reset(self) -> None:
        self._override_active = False
        self._reason = "Normal"
