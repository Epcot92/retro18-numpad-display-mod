"""GPU usage (%) and temperature (°C) monitor for the 8BitDo Retro 18 display."""
from __future__ import annotations

import ctypes
from ctypes import POINTER, byref, c_int, c_uint, c_void_p
import subprocess

NVML_SUCCESS = 0
NVML_TEMPERATURE_GPU = 0


def format_gpu_stats_text(gpu_percent: int | None, temp_c: int | None) -> str:
    """Format GPU usage (%) and temperature (°C) into an exact 9-char 7-segment string."""
    if gpu_percent is None or temp_c is None:
        return "G --  --C"
    u = max(0, min(100, int(round(gpu_percent))))
    t = max(-99, min(999, int(round(temp_c))))
    return f"G{u:3d} {t:3d}C"


class _NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", c_uint), ("memory", c_uint)]


class GpuStatsMonitor:
    """Read NVIDIA GPU utilization (%) and temperature (°C) via NVML with nvidia-smi fallback."""

    def __init__(self) -> None:
        self._nvml: ctypes.WinDLL | None = None
        self._handle: c_void_p | None = None
        self._initialized = False
        self._init_nvml()

    def _init_nvml(self) -> None:
        try:
            nvml = ctypes.WinDLL("nvml.dll")
            nvml.nvmlInit_v2.argtypes = []
            nvml.nvmlInit_v2.restype = c_int
            nvml.nvmlShutdown.argtypes = []
            nvml.nvmlShutdown.restype = c_int
            nvml.nvmlDeviceGetHandleByIndex_v2.argtypes = [c_uint, POINTER(c_void_p)]
            nvml.nvmlDeviceGetHandleByIndex_v2.restype = c_int
            nvml.nvmlDeviceGetUtilizationRates.argtypes = [c_void_p, POINTER(_NvmlUtilization)]
            nvml.nvmlDeviceGetUtilizationRates.restype = c_int
            nvml.nvmlDeviceGetTemperature.argtypes = [c_void_p, c_uint, POINTER(c_uint)]
            nvml.nvmlDeviceGetTemperature.restype = c_int

            if nvml.nvmlInit_v2() != NVML_SUCCESS:
                return
            self._nvml = nvml
            self._initialized = True

            handle = c_void_p()
            if nvml.nvmlDeviceGetHandleByIndex_v2(0, byref(handle)) != NVML_SUCCESS or not handle.value:
                self.close()
                return
            self._handle = handle
        except (OSError, AttributeError):
            self.close()

    def close(self) -> None:
        """Shut down NVML cleanly if initialized."""
        if self._initialized and self._nvml is not None:
            try:
                self._nvml.nvmlShutdown()
            except Exception:
                pass
        self._initialized = False
        self._handle = None
        self._nvml = None

    def _sample_nvml(self) -> tuple[int, int] | None:
        if not self._initialized or self._nvml is None or self._handle is None:
            return None
        try:
            util = _NvmlUtilization()
            if self._nvml.nvmlDeviceGetUtilizationRates(self._handle, byref(util)) != NVML_SUCCESS:
                return None
            temp_c = c_uint(0)
            if (
                self._nvml.nvmlDeviceGetTemperature(self._handle, NVML_TEMPERATURE_GPU, byref(temp_c))
                != NVML_SUCCESS
            ):
                return None
            return int(util.gpu), int(temp_c.value)
        except Exception:
            return None

    def _sample_nvidia_smi(self) -> tuple[int, int] | None:
        try:
            result = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=2.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode != 0 or not result.stdout:
                return None
            for raw_line in result.stdout.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 2:
                    return int(round(float(parts[0]))), int(round(float(parts[1])))
        except Exception:
            pass
        return None

    def sample(self) -> tuple[int | None, int | None]:
        """Return `(gpu_percent, temp_c)` or `(None, None)` if unreadable."""
        nvml_res = self._sample_nvml()
        if nvml_res is not None:
            return nvml_res
        smi_res = self._sample_nvidia_smi()
        if smi_res is not None:
            return smi_res
        return None, None
