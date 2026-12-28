import os
import subprocess
import sys
import textwrap
import unittest


class TaskWorkspaceUITests(unittest.TestCase):
    def test_offscreen_task_workspace_runs_and_displays_task(self):
        if sys.platform != "win32":
            self.skipTest("Windows job supervision")
        script = textwrap.dedent('''
            import tempfile, time
            from pathlib import Path
            from PySide6.QtWidgets import QApplication
            from devdock.data.projects import ProjectStore
            from devdock.ui.main_window import MainWindow
            app = QApplication([])
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                store = ProjectStore(root / "db.sqlite3")
                store.initialize()
                project = store.add(root)
                store.save_task(project.id, "Example", "echo stage5-hello")
                window = MainWindow(store)
                window._select_page(4)
                workspace = window.task_workspace
                workspace._run_task()
                deadline = time.monotonic() + 10
                while window.tasks.processes and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(.02)
                app.processEvents()
                assert not window.tasks.processes
                assert workspace.run_table.item(0, 2).text() == "Succeeded"
                assert workspace.run_table.item(0, 3).text() == "0"
                assert "stage5-hello" in workspace.output_view.toPlainText()
                window.close()
        ''')
        env = os.environ.copy()
        env["QT_QPA_PLATFORM"] = "offscreen"
        result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
