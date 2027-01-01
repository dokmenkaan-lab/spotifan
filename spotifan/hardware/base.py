"""Tum fan kontrol arka uclari icin ortak arayuz ve veri modelleri."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class FanInfo:
    """Sistemde algilanan tek bir fan kanali."""

    fan_id: str
    name: str
    hardware_name: str
    current_rpm: float = 0.0
    current_pwm: float = 0.0
    min_rpm: float = 700.0
    max_rpm: float = 2500.0
    controllable: bool = True


@dataclass
class ThermalSnapshot:
    """CPU, GPU ve diger sicaklik sensorlerinin anlik ozeti."""

    cpu_temp_c: Optional[float] = None
    gpu_temp_c: Optional[float] = None
    max_temp_c: Optional[float] = None
    hottest_sensor: str = "Bilinmiyor"


class FanBackend(ABC):
    """Fan okuma/yazma ve sicaklik izleme icin soyut temel sinif."""

    backend_id: str = "base"
    display_name: str = "Base"

    @abstractmethod
    def connect(self) -> None:
        """Donanim baglantisini acar ve sensorleri tarar."""

    @abstractmethod
    def list_fans(self) -> List[FanInfo]:
        """Kullanilabilir fanlarin guncel durumunu dondurur."""

    @abstractmethod
    def set_fan_pwm(self, fan_id: str, duty_percent: float) -> None:
        """Belirtilen fanin PWM degerini (0..100) ayarlar."""

    @abstractmethod
    def restore_all_auto(self) -> None:
        """Tum fanlari donanimin/BIOS'un otomatik kontrolune geri dondurur."""

    @abstractmethod
    def read_thermals(self) -> ThermalSnapshot:
        """Anlik CPU/GPU sicakliklarini dondurur."""

    def on_thermal_override(self) -> None:
        """Asiri isinmada guvenlik aksiyonu: PWM fanlarda %100 sogutma uygular."""
        for fan in self.list_fans():
            self.set_fan_pwm(fan.fan_id, 100.0)

    def close(self) -> None:
        """Guvenli kapatma: once fanlari otomatiğe alir."""
        self.restore_all_auto()
