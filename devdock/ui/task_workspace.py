from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QSplitter, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)

from devdock.system.terminals import available_terminals, open_terminal
from devdock.system.tasks import MAX_OUTPUT_CHARS


PRESETS = {
    "Custom": "",
    "npm: install dependencies": "npm install",
    "npm: run tests": "npm test",
    "npm: build": "npm run build",
    "Python: unittest": "python -m unittest discover",
}


class TaskDialog(QDialog):
    def __init__(self, task=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Reusable task")
        self.resize(520, 260)
        layout = QFormLayout(self)
        self.preset = QComboBox()
        self.preset.addItems(PRESETS)
        self.name = QLineEdit(task.name if task else "")
        self.command = QLineEdit(task.command if task else "")
        self.directory = QLineEdit(task.working_dir if task else ".")
        self.preset.currentTextChanged.connect(self._preset_changed)
        layout.addRow("Template", self.preset)
        layout.addRow("Task name", self.name)
        layout.addRow("Command", self.command)
        layout.addRow("Working folder (relative)", self.directory)
        layout.addRow(QLabel("Tasks run without interactive input. Review commands before running."))
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _preset_changed(self, preset):
        command = PRESETS[preset]
        if command:
            self.command.setText(command)
            if not self.name.text().strip():
                self.name.setText(preset)

    def values(self):
        return self.name.text(), self.command.text(), self.directory.text()


class TaskWorkspace(QWidget):
    def __init__(self, store, manager, parent=None):
        super().__init__(parent)
        self.store, self.manager = store, manager
        self._terminals = {}
        self._rendered_run = None
        self._build()
        manager.changed.connect(self._run_changed)
        manager.output.connect(self._output_received)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._update_durations)
        self.clock.start(1000)

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 24)
        heading = QLabel("Terminal & tasks")
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)
        note = QLabel("Open an interactive console or run saved, non-interactive tasks.")
        note.setObjectName("muted")
        layout.addWidget(note)
        project_row = QHBoxLayout()
        project_row.addWidget(QLabel("Project"))
        self.project_box = QComboBox()
        self.project_box.currentIndexChanged.connect(self._project_changed)
        project_row.addWidget(self.project_box, 1)
        project_row.addWidget(QLabel("Terminal"))
        self.shell_box = QComboBox()
        project_row.addWidget(self.shell_box)
        project_row.addWidget(self._button("Refresh shells", self.refresh_shells))
        project_row.addWidget(self._button("Open terminal", self._open_terminal))
        layout.addLayout(project_row)
        task_row = QHBoxLayout()
        task_row.addWidget(QLabel("Task"))
        self.task_box = QComboBox()
        task_row.addWidget(self.task_box, 1)
        for label, callback in (("Add", self._add_task), ("Edit", self._edit_task), ("Remove", self._remove_task), ("Run task", self._run_task)):
            task_row.addWidget(self._button(label, callback))
        layout.addLayout(task_row)
        splitter = QSplitter(Qt.Vertical)
        self.run_table = QTableWidget(0, 5)
        self.run_table.setHorizontalHeaderLabels(["Project", "Task", "Status", "Exit code", "Duration"])
        self.run_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.run_table.setSelectionMode(QTableWidget.SingleSelection)
        self.run_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.run_table.verticalHeader().setVisible(False)
        self.run_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.run_table.itemSelectionChanged.connect(self._show_selected_output)
        splitter.addWidget(self.run_table)
        self.output_view = QTextEdit()
        self.output_view.setReadOnly(True)
        self.output_view.document().setMaximumBlockCount(5000)
        splitter.addWidget(self.output_view)
        layout.addWidget(splitter, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(self._button("Stop selected task", self._stop_task))
        buttons.addWidget(self._button("Clear selected output", self._clear_output))
        buttons.addStretch()
        layout.addLayout(buttons)
        info = QLabel("Task output and run history stay in memory. Native terminals are separate windows.")
        info.setObjectName("muted")
        layout.addWidget(info)
        self.refresh_shells()

    @staticmethod
    def _button(label, callback):
        button = QPushButton(label)
        button.setObjectName("iconButton")
        button.clicked.connect(callback)
        return button

    def refresh_projects(self):
        current = self.project_box.currentData()
        self.project_box.blockSignals(True)
        self.project_box.clear()
        for project in self.store.list():
            self.project_box.addItem(project.name or project.path.name, project.id)
        index = self.project_box.findData(current)
        self.project_box.setCurrentIndex(index if index >= 0 else (0 if self.project_box.count() else -1))
        self.project_box.blockSignals(False)
        self._project_changed()

    def refresh_shells(self):
        current = self.shell_box.currentText()
        self._terminals = available_terminals()
        self.shell_box.clear()
        self.shell_box.addItems(self._terminals)
        index = self.shell_box.findText(current)
        if index >= 0:
            self.shell_box.setCurrentIndex(index)

    def _project(self):
        return next((p for p in self.store.list() if p.id == self.project_box.currentData()), None)

    def _project_changed(self):
        current = self.task_box.currentData()
        self.task_box.clear()
        project = self._project()
        if project:
            for task in self.store.tasks(project.id):
                self.task_box.addItem(task.name, task.id)
            index = self.task_box.findData(current)
            if index >= 0:
                self.task_box.setCurrentIndex(index)

    def _task(self, project):
        return next((task for task in self.store.tasks(project.id) if task.id == self.task_box.currentData()), None)

    def _open_terminal(self):
        project = self._project()
        if not project:
            QMessageBox.information(self, "No project", "Register a project first.")
            return
        try:
            open_terminal(project.path, self.shell_box.currentText(), self._terminals)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Terminal unavailable", str(error))
        else:
            self.store.mark_opened(project.id)

    def _add_task(self):
        self._task_dialog(False)

    def _edit_task(self):
        self._task_dialog(True)

    def _task_dialog(self, edit):
        project = self._project()
        if not project:
            QMessageBox.information(self, "No project", "Register a project first.")
            return
        task = self._task(project) if edit else None
        if edit and not task:
            QMessageBox.information(self, "No task", "Select a task first.")
            return
        dialog = TaskDialog(task, self)
        while dialog.exec() == QDialog.Accepted:
            try:
                task_id = self.store.save_task(project.id, *dialog.values(), task_id=task.id if task else None)
            except (ValueError, OSError) as error:
                QMessageBox.warning(self, "Cannot save task", str(error))
                continue
            self._project_changed()
            self.task_box.setCurrentIndex(self.task_box.findData(task_id))
            break

    def _remove_task(self):
        project = self._project()
        task = self._task(project) if project else None
        if not task:
            return
        if QMessageBox.question(self, "Remove task", f"Remove saved task {task.name}? Running copies will continue.") == QMessageBox.Yes:
            self.store.remove_task(project.id, task.id)
            self._project_changed()

    def _run_task(self):
        project = self._project()
        task = self._task(project) if project else None
        if not task:
            QMessageBox.information(self, "No task", "Add and select a task first.")
            return
        try:
            run_id = self.manager.start(project, task)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "Cannot start task", str(error))
            return
        self.store.mark_opened(project.id)
        for row in range(self.run_table.rowCount()):
            if self.run_table.item(row, 0).data(Qt.UserRole) == run_id:
                self.run_table.selectRow(row)
                break

    def _run_changed(self, run_id):
        run = self.manager.runs[run_id]
        row = next((row for row in range(self.run_table.rowCount()) if self.run_table.item(row, 0).data(Qt.UserRole) == run_id), None)
        if row is None:
            row = self.run_table.rowCount()
            self.run_table.insertRow(row)
        values = (run.project_name, run.task_name, run.status, str(run.exit_code) if run.exit_code is not None else "—", f"{run.elapsed():.1f}s")
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            if column == 0:
                item.setData(Qt.UserRole, run_id)
            self.run_table.setItem(row, column, item)

    def _update_durations(self):
        for row in range(self.run_table.rowCount()):
            item = self.run_table.item(row, 0)
            if item:
                run = self.manager.runs.get(item.data(Qt.UserRole))
                if run:
                    self.run_table.item(row, 4).setText(f"{run.elapsed():.1f}s")

    def _selected_run_id(self):
        row = self.run_table.currentRow()
        item = self.run_table.item(row, 0) if row >= 0 else None
        return item.data(Qt.UserRole) if item else None

    def _insert_output(self, text, error):
        cursor = self.output_view.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#f87171" if error else "#e5e7eb"))
        cursor.insertText(text, fmt)
        self.output_view.setTextCursor(cursor)

    def _show_selected_output(self):
        run_id = self._selected_run_id()
        self._rendered_run = run_id
        self.output_view.clear()
        run = self.manager.runs.get(run_id)
        if run:
            for text, error in run.output:
                self._insert_output(text, error)

    def _output_received(self, run_id, text, error):
        if run_id == self._rendered_run:
            self._insert_output(text, error)
            if self.output_view.document().characterCount() > MAX_OUTPUT_CHARS + 10000:
                self._show_selected_output()

    def _stop_task(self):
        run_id = self._selected_run_id()
        if run_id in self.manager.processes and QMessageBox.question(self, "Stop task", "Stop this DevDock-launched task and its child processes?") == QMessageBox.Yes:
            self.manager.stop(run_id)

    def _clear_output(self):
        run_id = self._selected_run_id()
        if run_id is not None:
            self.manager.clear_output(run_id)
            self.output_view.clear()
