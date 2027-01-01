"""NVIDIA NVML (nvml.dll) uzerinden dogrudan laptop GPU fan kontrol arka ucu (ctypes)."""

from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from spotifan.hardware.base import FanBackend, FanInfo, ThermalSnapshot

logger = logging.getLogger(__name__)

NVML_SUCCESS = 0
NVML_TEMPERATURE_GPU = 0
NVML_FAN_POLICY_TEMPERATURE_CONTINOUS_SW = 0
NVML_FAN_POLICY_MANUAL = 1


def _load_nvml() -> Optional[ctypes.CDLL]:
    if sys.platform != "win32":
        return None
    candidates = [
        "nvml.dll",
        r"C:\Windows\System32\nvml.dll",
        r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll",
    ]
    for path in candidates:
        if path != "nvml.dll" and not Path(path).exists():
            continue
        try:
            return ctypes.CDLL(path)
        except OSError:
            continue
    return None


class WindowsNVMLBackend(FanBackend):
    """NVIDIA surucusundeki nvml.dll ile dogrudan GPU fan hizini ve sicakligini okur/yazar."""

    backend_id = "windows_nvml"
    display_name = "NVIDIA GPU (NVML)"

    def __init__(self) -> None:
        self._nvml: Optional[ctypes.CDLL] = None
        self._handles: Dict[str, tuple[Any, int]] = {}  # fan_id -> (device_handle, fan_idx)
        self._gpu_handles: List[tuple[str, Any]] = []
        self._fans: Dict[str, FanInfo] = {}
        self._connected = False

    def connect(self) -> None:
        nvml = _load_nvml()
        if nvml is None:
            raise FileNotFoundError("NVIDIA NVML (nvml.dll) bulunamadi.")

        if nvml.nvmlInit_v2() != NVML_SUCCESS:
            raise RuntimeError("nvmlInit_v2 basarisiz oldu.")

        self._nvml = nvml
        self._handles.clear()
        self._gpu_handles.clear()
        self._fans.clear()

        count = ctypes.c_uint(0)
        if nvml.nvmlDeviceGetCount_v2(ctypes.byref(count)) != NVML_SUCCESS or count.value == 0:
            self.close()
            raise RuntimeError("NVIDIA GPU algilanamadi.")

        has_set_fan = hasattr(nvml, "nvmlDeviceSetFanSpeed_v2")
        has_get_num_fans = hasattr(nvml, "nvmlDeviceGetNumFans")

        for dev_idx in range(count.value):
            handle = ctypes.c_void_p()
            if nvml.nvmlDeviceGetHandleByIndex_v2(dev_idx, ctypes.byref(handle)) != NVML_SUCCESS:
                continue

            name_buf = ctypes.create_string_buffer(96)
            gpu_name = f"NVIDIA GPU #{dev_idx}"
            if nvml.nvmlDeviceGetName(handle, name_buf, 96) == NVML_SUCCESS:
                gpu_name = name_buf.value.decode("utf-8", errors="ignore").strip() or gpu_name
            self._gpu_handles.append((gpu_name, handle))

            num_fans = 1
            if has_get_num_fans:
                nf = ctypes.c_uint(0)
                if nvml.nvmlDeviceGetNumFans(handle, ctypes.byref(nf)) == NVML_SUCCESS and nf.value > 0:
                    num_fans = int(nf.value)

            for fan_idx in range(num_fans):
                speed = ctypes.c_uint(0)
                ok_speed = False
                if hasattr(nvml, "nvmlDeviceGetFanSpeed_v2"):
                    ok_speed = nvml.nvmlDeviceGetFanSpeed_v2(handle, fan_idx, ctypes.byref(speed)) == NVML_SUCCESS
                if not ok_speed:
                    ok_speed = nvml.nvmlDeviceGetFanSpeed(handle, ctypes.byref(speed)) == NVML_SUCCESS

                if not ok_speed or not has_set_fan:
                    continue

                # Gercekten kontrol edilebiliyor mu diye mevcut hizi yazip test et, hemen otoya al
                test_rc = nvml.nvmlDeviceSetFanSpeed_v2(handle, fan_idx, int(max(30, speed.value)))
                if test_rc == NVML_SUCCESS:
                    if hasattr(nvml, "nvmlDeviceSetDefaultFanSpeed_v2"):
                        nvml.nvmlDeviceSetDefaultFanSpeed_v2(handle, fan_idx)
                    fan_id = f"nvml:{dev_idx}:{fan_idx}"
                    self._handles[fan_id] = (handle, fan_idx)
                    self._fans[fan_id] = FanInfo(
                        fan_id=fan_id,
                        name=f"{gpu_name} Fan #{fan_idx + 1} [NVML]",
                        hardware_name=gpu_name,
                        current_rpm=round(1800.0 + (speed.value / 100.0) * 3400.0, 0),
                        current_pwm=float(speed.value),
                        min_rpm=1800.0,
                        max_rpm=5200.0,
                        controllable=True,
                    )

        self._connected = True

    def list_fans(self) -> List[FanInfo]:
        if not self._connected or self._nvml is None:
            return []
        out: List[FanInfo] = []
        for fan_id, (handle, fan_idx) in self._handles.items():
            info = self._fans[fan_id]
            speed = ctypes.c_uint(0)
            ok = False
            if hasattr(self._nvml, "nvmlDeviceGetFanSpeed_v2"):
                ok = self._nvml.nvmlDeviceGetFanSpeed_v2(handle, fan_idx, ctypes.byref(speed)) == NVML_SUCCESS
            elif hasattr(self._nvml, "nvmlDeviceGetFanSpeed"):
                ok = self._nvml.nvmlDeviceGetFanSpeed(handle, ctypes.byref(speed)) == NVML_SUCCESS
            if ok:
                info.current_pwm = float(speed.value)
                info.current_rpm = round(info.min_rpm + (speed.value / 100.0) * (info.max_rpm - info.min_rpm), 0)
            out.append(FanInfo(**info.__dict__))
        return out

    def set_fan_pwm(self, fan_id: str, duty_percent: float) -> None:
        if not self._connected or self._nvml is None or fan_id not in self._handles:
            return
        handle, fan_idx = self._handles[fan_id]
        val = int(round(max(0.0, min(100.0, duty_percent))))
        try:
            self._nvml.nvmlDeviceSetFanSpeed_v2(handle, fan_idx, val)
            self._fans[fan_id].current_pwm = float(val)
        except Exception as exc:
            logger.debug("NVML fan hizi yazilamadi (%s): %s", fan_id, exc)

    def restore_all_auto(self) -> None:
        if not self._connected or self._nvml is None:
            return
        for fan_id, (handle, fan_idx) in self._handles.items():
            try:
                if hasattr(self._nvml, "nvmlDeviceSetDefaultFanSpeed_v2"):
                    self._nvml.nvmlDeviceSetDefaultFanSpeed_v2(handle, fan_idx)
                elif hasattr(self._nvml, "nvmlDeviceSetFanControlPolicy"):
                    self._nvml.nvmlDeviceSetFanControlPolicy(
                        handle, fan_idx, NVML_FAN_POLICY_TEMPERATURE_CONTINOUS_SW
                    )
            except Exception as exc:
                logger.debug("NVML otomatik moda alinamadi (%s): %s", fan_id, exc)

    def read_thermals(self) -> ThermalSnapshot:
        if not self._connected or self._nvml is None:
            return ThermalSnapshot()
        max_gpu: Optional[float] = None
        hottest = "NVIDIA GPU"
        for gpu_name, handle in self._gpu_handles:
            temp = ctypes.c_uint(0)
            if self._nvml.nvmlDeviceGetTemperature(handle, NVML_TEMPERATURE_GPU, ctypes.byref(temp)) == NVML_SUCCESS:
                t = float(temp.value)
                if max_gpu is None or t > max_gpu:
                    max_gpu = t
                    hottest = gpu_name
        return ThermalSnapshot(
            cpu_temp_c=None,
            gpu_temp_c=max_gpu,
            max_temp_c=max_gpu,
            hottest_sensor=hottest if max_gpu is not None else "Bilinmiyor",
        )

    def close(self) -> None:
        self.restore_all_auto()
        if self._nvml is not None:
            try:
                self._nvml.nvmlShutdown()
            except Exception:
                pass
            self._nvml = None
        self._handles.clear()
        self._gpu_handles.clear()
        self._connected = False
