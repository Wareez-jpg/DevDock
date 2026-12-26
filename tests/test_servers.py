import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

import psutil
from PySide6.QtCore import QCoreApplication

from devdock.data.projects import ProjectStore
from devdock.system.servers import ServerManager, port_conflict


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = ProjectStore(self.root / "test.sqlite3")
        self.store.initialize()
        self.project = self.store.add(self.root)
        self.manager = ServerManager()
        self.output = []
        self.manager.output.connect(lambda project_id, text, error: self.output.append((text, error)))

    def tearDown(self):
        self.manager.shutdown()
        self.temp.cleanup()

    def wait_until(self, predicate):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(0.02)
        self.fail("Timed out waiting for server state/output")

    def test_launch_output_restart_and_stop(self):
        if sys.platform != "win32":
            self.skipTest("Windows job supervision")
        script = self.root / "server.py"
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        script.write_text(f"import socket, sys, time\ns = socket.socket()\ns.bind(('127.0.0.1', {port}))\ns.listen()\nprint('ready', flush=True)\nprint('problem', file=sys.stderr, flush=True)\ntime.sleep(60)\n", encoding="utf-8")
        self.store.configure(self.project.id, f'"{sys.executable}" -u server.py', port)
        project = self.store.list()[0]
        self.assertIsNone(self.manager.start(project))
        self.wait_until(lambda: any("ready" in text for text, error in self.output) and any("problem" in text and error for text, error in self.output))
        self.assertEqual(self.manager.state(project.id), "Running")
        self.assertIsNotNone(port_conflict(port))
        root = psutil.Process(self.manager.processes[project.id].processId())
        children = [(child.pid, child.create_time()) for child in root.children(recursive=True)]
        self.assertTrue(children)
        self.manager.stop(project.id, project)
        self.wait_until(lambda: sum("ready" in text for text, error in self.output) >= 2)
        for pid, created in children:
            try:
                self.assertNotEqual(psutil.Process(pid).create_time(), created)
            except psutil.NoSuchProcess:
                pass
        self.manager.stop(project.id)
        self.wait_until(lambda: project.id not in self.manager.processes)
        self.assertEqual(self.manager.state(project.id), "Stopped")

    def test_busy_port_blocks_start(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            self.assertIsNotNone(port_conflict(port))
            self.store.configure(self.project.id, "unused", port)
            error = self.manager.start(self.store.list()[0])
            self.assertIn(str(port), error)
            self.assertEqual(self.manager.state(self.project.id), "Error")

    def test_failed_command_becomes_error(self):
        if sys.platform != "win32":
            self.skipTest("Windows job supervision")
        self.store.configure(self.project.id, "devdock_nonexistent_command_12345", None)
        self.assertIsNone(self.manager.start(self.store.list()[0]))
        self.wait_until(lambda: self.manager.state(self.project.id) == "Error")
        self.assertTrue(any(error for text, error in self.output))
