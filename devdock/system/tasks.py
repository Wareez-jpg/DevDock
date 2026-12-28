"""Run non-interactive tasks under the same Windows job safety as servers."""
from __future__ import annotations

import codecs
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Signal

from devdock.data.projects import Project, SavedTask

MAX_OUTPUT_CHARS = 200_000


@dataclass
class TaskRun:
    id: int
    task_id: int
    project_id: int
    project_name: str
    task_name: str
    started: float
    status: str = "Starting"
    exit_code: int | None = None
    duration: float | None = None
    output: list[tuple[str, bool]] = field(default_factory=list)
    output_length: int = 0

    def elapsed(self) -> float:
        return self.duration if self.duration is not None else time.monotonic() - self.started


class TaskManager(QObject):
    changed = Signal(int)
    output = Signal(int, str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.runs: dict[int, TaskRun] = {}
        self.processes: dict[int, QProcess] = {}
        self._decoders = {}
        self._next_id = 1
        self._stopping: set[int] = set()
        self._finished_processes: list[QProcess] = []

    def start(self, project: Project, task: SavedTask) -> int:
        if task.project_id != project.id:
            raise ValueError("Task does not belong to this project.")
        root = project.path.resolve()
        work = (root / task.working_dir).resolve()
        if not work.is_relative_to(root) or not work.is_dir():
            raise ValueError("The task working folder is unavailable or outside the project.")
        if not task.command.strip():
            raise ValueError("The task has no command.")
        run_id = self._next_id
        self._next_id += 1
        run = TaskRun(run_id, task.id, project.id, project.name or project.path.name, task.name, time.monotonic())
        process = QProcess(self)
        process.setWorkingDirectory(str(work))
        process.setProgram(sys.executable)
        process.setArguments([str(Path(__file__).with_name("job_runner.py")), task.command])
        self.runs[run_id] = run
        self.processes[run_id] = process
        self._decoders[run_id] = (codecs.getincrementaldecoder("utf-8")("replace"), codecs.getincrementaldecoder("utf-8")("replace"))
        process.readyReadStandardOutput.connect(lambda: self._read(run_id, process, False))
        process.readyReadStandardError.connect(lambda: self._read(run_id, process, True))
        process.started.connect(lambda: self._started(run_id, process))
        process.errorOccurred.connect(lambda error: self._error(run_id, process, error))
        process.finished.connect(lambda code, status: self._finished(run_id, process, code, status))
        self.changed.emit(run_id)
        process.start()
        return run_id

    def _started(self, run_id, process):
        if run_id in self._stopping:
            process.kill()
            return
        self.runs[run_id].status = "Running"
        self.changed.emit(run_id)

    def _append(self, run_id: int, text: str, error: bool):
        if not text:
            return
        run = self.runs[run_id]
        run.output.append((text, error))
        run.output_length += len(text)
        while run.output_length > MAX_OUTPUT_CHARS and run.output:
            excess = run.output_length - MAX_OUTPUT_CHARS
            first, is_error = run.output[0]
            removed = min(excess, len(first))
            if removed == len(first):
                run.output.pop(0)
            else:
                run.output[0] = (first[removed:], is_error)
            run.output_length -= removed
        self.output.emit(run_id, text, error)

    def _read(self, run_id, process, error, final=False):
        if run_id not in self._decoders:
            return
        data = process.readAllStandardError() if error else process.readAllStandardOutput()
        decoder = self._decoders[run_id][int(error)]
        self._append(run_id, decoder.decode(bytes(data), final=final), error)

    def _error(self, run_id, process, error):
        if error == QProcess.FailedToStart and run_id in self.processes:
            self._append(run_id, process.errorString(), True)
            self._complete(run_id, process, "Failed to start", None)

    def _finished(self, run_id, process, code, status):
        if run_id not in self.processes:
            return
        self._read(run_id, process, False, final=True)
        self._read(run_id, process, True, final=True)
        stopped = run_id in self._stopping
        result = "Stopped" if stopped else "Succeeded" if code == 0 and status == QProcess.NormalExit else "Failed"
        self._complete(run_id, process, result, None if stopped else code)

    def _complete(self, run_id, process, status, code):
        run = self.runs[run_id]
        run.duration = time.monotonic() - run.started
        run.status, run.exit_code = status, code
        self.processes.pop(run_id, None)
        self._decoders.pop(run_id, None)
        self._stopping.discard(run_id)
        self.changed.emit(run_id)
        # Keep completed Qt objects alive until the manager is destroyed. Deferred
        # deletion can race with Python callback ownership during event dispatch.
        self._finished_processes.append(process)

    def stop(self, run_id: int):
        process = self.processes.get(run_id)
        if not process:
            return
        self._stopping.add(run_id)
        self.runs[run_id].status = "Stopping"
        self.changed.emit(run_id)
        process.kill()

    def clear_output(self, run_id: int):
        run = self.runs[run_id]
        run.output.clear()
        run.output_length = 0

    def shutdown(self):
        for run_id, process in list(self.processes.items()):
            self.stop(run_id)
            process.waitForFinished(3000)
