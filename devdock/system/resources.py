from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
import time

import psutil


@dataclass(frozen=True)
class ResourceSnapshot:
    cpu_percent: float
    memory_percent: float
    memory_used_gb: float
    memory_total_gb: float
    uptime: str


def read_resources() -> ResourceSnapshot:
    memory = psutil.virtual_memory()
    uptime_seconds = max(0, time.time() - psutil.boot_time())
    return ResourceSnapshot(
        cpu_percent=psutil.cpu_percent(interval=None),
        memory_percent=memory.percent,
        memory_used_gb=memory.used / (1024**3),
        memory_total_gb=memory.total / (1024**3),
        uptime=str(timedelta(seconds=int(uptime_seconds))),
    )
