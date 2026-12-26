from __future__ import annotations

from dataclasses import dataclass
import socket

import psutil

from devdock.system.processes import describe_process

DEV_PROCESS_TOKENS = ("node", "python", "uvicorn", "gunicorn", "java", "dotnet", "ruby", "php", "go")


@dataclass(frozen=True)
class Listener:
    protocol: str
    address: str
    port: int
    pid: int | None
    process_name: str
    likely_development: bool


def is_likely_development_process(process_name: str) -> bool:
    name = process_name.casefold()
    return any(token in name for token in DEV_PROCESS_TOKENS)


def list_listeners() -> list[Listener]:
    listeners: list[Listener] = []
    seen: set[tuple[str, str, int, int | None]] = set()
    try:
        connections = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, OSError, RuntimeError):
        return listeners

    for connection in connections:
        if not connection.laddr or (connection.type == socket.SOCK_STREAM and connection.status != psutil.CONN_LISTEN):
            continue
        host, port = connection.laddr.ip, connection.laddr.port
        protocol = "TCP" if connection.type == socket.SOCK_STREAM else "UDP"
        key = (protocol, host, port, connection.pid)
        if key in seen:
            continue
        seen.add(key)
        details = describe_process(connection.pid)
        name = details.name if details else "Unavailable"
        listeners.append(Listener(protocol, host, port, connection.pid, name, is_likely_development_process(name)))
    return sorted(listeners, key=lambda item: (item.port, item.address, item.protocol))
