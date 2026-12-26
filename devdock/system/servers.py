from __future__ import annotations

import socket
import sys
from pathlib import Path

import psutil
from PySide6.QtCore import QObject, QProcess, Signal

from devdock.data.projects import Project
from devdock.network.listeners import list_listeners


def port_conflict(port: int) -> str | None:
    """A bind check catches conflicts even when listener inspection is denied."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            matches = [item for item in list_listeners() if item.protocol == "TCP" and item.port == port]
            if matches:
                item = matches[0]
                return f"Port {port} is in use by {item.process_name} (PID {item.pid or 'unavailable'})."
            return f"Port {port} is unavailable; process details could not be determined."
    return None


class ServerManager(QObject):
    output = Signal(int, str, bool)
    changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.processes: dict[int, QProcess] = {}
        self.states: dict[int, str] = {}
        self.restarts: dict[int, Project] = {}
        self.stopping: set[int] = set()
        self.identities: dict[int, tuple[int, float]] = {}

    def state(self, project_id: int) -> str:
        return self.states.get(project_id, "Stopped")

    def start(self, project: Project) -> str | None:
        if project.id in self.processes:
            return "This project is already running."
        if not project.path.is_dir():
            return self._fail(project.id, "The project folder is unavailable.")
        if not project.command.strip():
            return self._fail(project.id, "Configure a development command first.")
        if project.port:
            conflict = port_conflict(project.port)
            if conflict:
                return self._fail(project.id, conflict)
        process = QProcess(self)
        process.setWorkingDirectory(str(project.path))
        process.setProgram(sys.executable)
        process.setArguments([str(Path(__file__).with_name("job_runner.py")), project.command])
        process.readyReadStandardOutput.connect(lambda: self._read(project.id, process, False))
        process.readyReadStandardError.connect(lambda: self._read(project.id, process, True))
        process.started.connect(lambda: self._started(project.id))
        process.errorOccurred.connect(lambda error: self._error(project.id, process, error))
        process.finished.connect(lambda code, status: self._finished(project.id, process, code, status))
        self.processes[project.id] = process
        self.states[project.id] = "Starting"
        self.changed.emit(project.id)
        process.start()
        return None

    def _fail(self, project_id: int, message: str) -> str:
        self.states[project_id] = "Error"
        self.output.emit(project_id, message, True)
        self.changed.emit(project_id)
        return message

    def _started(self, project_id: int) -> None:
        process = self.processes.get(project_id)
        if project_id in self.stopping:
            if process:
                process.kill()
            return
        try:
            if process:
                root = psutil.Process(process.processId())
                self.identities[project_id] = (root.pid, root.create_time())
        except (psutil.Error, OSError):
            pass
        self.states[project_id] = "Running"
        self.changed.emit(project_id)

    def _read(self, project_id: int, process: QProcess, error: bool) -> None:
        data = process.readAllStandardError() if error else process.readAllStandardOutput()
        self.output.emit(project_id, bytes(data).decode("utf-8", errors="replace"), error)

    def _error(self, project_id: int, process: QProcess, error) -> None:
        if error == QProcess.FailedToStart:
            self.processes.pop(project_id, None)
            self.identities.pop(project_id, None)
            self.stopping.discard(project_id)
            self.restarts.pop(project_id, None)
            self._fail(project_id, process.errorString())
            process.deleteLater()

    def _finished(self, project_id: int, process: QProcess, code: int, status) -> None:
        self._read(project_id, process, False)
        self._read(project_id, process, True)
        self.processes.pop(project_id, None)
        self.identities.pop(project_id, None)
        stopped = project_id in self.stopping
        self.stopping.discard(project_id)
        self.states[project_id] = "Stopped" if stopped or (code == 0 and status == QProcess.NormalExit) else "Error"
        self.changed.emit(project_id)
        process.deleteLater()
        project = self.restarts.pop(project_id, None)
        if project:
            self.start(project)

    def stop(self, project_id: int, restart: Project | None = None) -> None:
        process = self.processes.get(project_id)
        if process is None:
            return
        if restart:
            self.restarts[project_id] = restart
        self.stopping.add(project_id)
        self.states[project_id] = "Stopping"
        self.changed.emit(project_id)
        # QProcess retains the original OS process handle; it does not look up a PID.
        # Killing the supervisor closes its Windows job, which kills its descendants.
        process.kill()

    def owns_pid(self, project_id: int, pid: int | None) -> bool:
        process = self.processes.get(project_id)
        identity = self.identities.get(project_id)
        if not process or not pid or not identity or process.processId() != identity[0]:
            return False
        try:
            root = psutil.Process(identity[0])
            if root.create_time() != identity[1]:
                return False
            return pid == root.pid or any(child.pid == pid for child in root.children(recursive=True))
        except (psutil.Error, OSError):
            return False

    def shutdown(self) -> None:
        self.restarts.clear()
        for project_id, process in list(self.processes.items()):
            self.stop(project_id)
            process.waitForFinished(3000)
