from __future__ import annotations

from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class ProcessDetails:
    pid: int
    name: str
    executable: str | None


def describe_process(pid: int | None) -> ProcessDetails | None:
    if pid is None:
        return None
    try:
        process = psutil.Process(pid)
        return ProcessDetails(pid=pid, name=process.name(), executable=process.exe() or None)
    except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
        return None
