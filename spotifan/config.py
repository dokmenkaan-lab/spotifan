"""Uygulama yapilandirmasi ve kalici ayar yonetimi."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List


CONFIG_FILENAME = "spotifan_config.json"


@dataclass
class FanSettings:
    """Tek bir fan icin kullanici ayarlari ve kalibrasyon verisi."""

    fan_id: str
    enabled: bool = True
    blade_count: int = 7
    min_pwm: float = 25.0
    max_pwm: float = 100.0
    role: str = "melody"  # "melody" | "bass" | "treble"
    # Kalibrasyon noktaları: [(pwm_percent, measured_rpm), ...]
    calibration_points: List[List[float]] = field(default_factory=list)


@dataclass
class AppConfig:
    """Genel uygulama ayarlari."""

    backend: str = "auto"  # "auto" | "windows_lhm" | "linux_hwmon" | "simulator"
    play_mode: str = "melody"  # "melody" | "rhythm" | "harmony" | "test_melody"
    test_melody_name: str = "imperial_march"
    max_safe_temp_c: float = 80.0
    emergency_temp_c: float = 85.0
    cooldown_temp_c: float = 72.0
    update_hz: float = 20.0
    smoothing_alpha: float = 0.45
    audio_sensitivity: float = 1.0
    audio_preview_enabled: bool = False
    lhm_dll_path: str = "libs/LibreHardwareMonitorLib.dll"
    fans: Dict[str, FanSettings] = field(default_factory=dict)

    def get_fan_settings(self, fan_id: str, default_role: str = "melody") -> FanSettings:
        if fan_id not in self.fans:
            self.fans[fan_id] = FanSettings(fan_id=fan_id, role=default_role)
        return self.fans[fan_id]

    def save(self, path: Path | str = CONFIG_FILENAME) -> None:
        target = Path(path)
        data = asdict(self)
        target.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path | str = CONFIG_FILENAME) -> "AppConfig":
        target = Path(path)
        if not target.exists():
            return cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()

        fans_raw = raw.pop("fans", {})
        fans: Dict[str, FanSettings] = {}
        for fid, fdata in fans_raw.items():
            if isinstance(fdata, dict):
                fans[fid] = FanSettings(**{k: v for k, v in fdata.items() if k in FanSettings.__dataclass_fields__})

        valid_fields = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        cfg = cls(**valid_fields)
        cfg.fans = fans
        return cfg
