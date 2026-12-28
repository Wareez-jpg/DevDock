import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import psutil
from PySide6.QtCore import QCoreApplication

from devdock.data.projects import ProjectStore
from devdock.system.tasks import TaskManager
from devdock.system.terminals import open_terminal


class TaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = ProjectStore(self.root / "db.sqlite3")
        self.store.initialize()
        self.project = self.store.add(self.root)
        self.manager = TaskManager()

    def tearDown(self):
        self.manager.shutdown()
        self.temp.cleanup()

    def wait_until(self, predicate):
        end = time.monotonic() + 10
        while time.monotonic() < end:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(0.02)
        self.fail("Timed out waiting for task")

    def test_task_settings_persist_and_validate_working_folder(self):
        (self.root / "sub").mkdir()
        task_id = self.store.save_task(self.project.id, "Test", "python -m unittest", "sub")
        self.store.initialize()
        task = self.store.tasks(self.project.id)[0]
        self.assertEqual((task.id, task.working_dir), (task_id, "sub"))
        self.store.save_task(self.project.id, "Tests", "python -V", ".", task_id)
        self.assertEqual(self.store.tasks(self.project.id)[0].name, "Tests")
        with self.assertRaises(ValueError):
            self.store.save_task(self.project.id, "Escape", "test", "..")
        self.store.remove_task(self.project.id, task_id)
        self.assertEqual(self.store.tasks(self.project.id), [])

    def test_parallel_tasks_capture_output_exit_codes_and_duration(self):
        if sys.platform != "win32":
            self.skipTest("Windows job supervision")
        (self.root / "ok.py").write_text("import time\nprint('hello', flush=True)\ntime.sleep(.3)\n", encoding="utf-8")
        (self.root / "fail.py").write_text("import sys,time\nprint('problem', file=sys.stderr, flush=True)\ntime.sleep(.3)\nsys.exit(7)\n", encoding="utf-8")
        for name in ("ok", "fail"):
            self.store.save_task(self.project.id, name, f'"{sys.executable}" -u {name}.py')
        runs = [self.manager.start(self.project, task) for task in self.store.tasks(self.project.id)]
        self.assertEqual(len(self.manager.processes), 2)
        self.wait_until(lambda: all(run_id not in self.manager.processes for run_id in runs))
        by_name = {self.manager.runs[run_id].task_name: self.manager.runs[run_id] for run_id in runs}
        self.assertEqual((by_name["ok"].status, by_name["ok"].exit_code), ("Succeeded", 0))
        self.assertEqual((by_name["fail"].status, by_name["fail"].exit_code), ("Failed", 7))
        self.assertTrue(any("hello" in text and not err for text, err in by_name["ok"].output))
        self.assertTrue(any("problem" in text and err for text, err in by_name["fail"].output))
        self.assertGreater(by_name["ok"].duration, 0)
        self.manager.clear_output(by_name["ok"].id)
        self.assertEqual(by_name["ok"].output, [])

    def test_stop_kills_only_the_selected_tasks_children(self):
        if sys.platform != "win32":
            self.skipTest("Windows job supervision")
        (self.root / "slow.py").write_text("import time\nprint('ready',flush=True)\ntime.sleep(60)\n", encoding="utf-8")
        task_id = self.store.save_task(self.project.id, "Slow", f'"{sys.executable}" -u slow.py')
        task = self.store.tasks(self.project.id)[0]
        first, second = self.manager.start(self.project, task), self.manager.start(self.project, task)
        self.wait_until(lambda: all(any("ready" in text for text, _ in self.manager.runs[run].output) for run in (first, second)))
        children = [(p.pid, p.create_time()) for p in psutil.Process(self.manager.processes[first].processId()).children(recursive=True)]
        self.assertTrue(children)
        self.manager.stop(first)
        self.wait_until(lambda: first not in self.manager.processes)
        self.assertEqual(self.manager.runs[first].status, "Stopped")
        self.assertIn(second, self.manager.processes)
        for pid, created in children:
            try:
                self.assertNotEqual(psutil.Process(pid).create_time(), created)
            except psutil.NoSuchProcess:
                pass
        self.store.remove_task(self.project.id, task_id)

    def test_native_terminal_launch_uses_separate_console_and_project_directory(self):
        if sys.platform != "win32":
            self.skipTest("Windows consoles")
        with patch("devdock.system.terminals.subprocess.Popen") as launch:
            open_terminal(self.root, "Command Prompt", {"Command Prompt": "C:/Windows/System32/cmd.exe"})
        self.assertEqual(launch.call_args.kwargs["cwd"], str(self.root))
        self.assertEqual(launch.call_args.kwargs["creationflags"], subprocess.CREATE_NEW_CONSOLE)
        with self.assertRaises(ValueError):
            open_terminal(self.root, "Missing", {})
