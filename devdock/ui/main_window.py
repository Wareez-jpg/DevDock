from __future__ import annotations

from pathlib import Path
from datetime import datetime
import os
import shutil

from PySide6.QtCore import QTimer, Qt, QUrl, QProcess
from PySide6.QtGui import QColor, QDesktopServices, QTextCharFormat, QTextCursor
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMainWindow, QMessageBox, QPushButton, QStackedWidget, QInputDialog,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView, QTextEdit)

from devdock.data.projects import ProjectStore
from devdock.git.status import GitStatus, status_for
from devdock.network.listeners import list_listeners
from devdock.system.resources import read_resources
from devdock.system.servers import ServerManager
from devdock.ui.styles import DARK_STYLE


class MetricCard(QFrame):
    def __init__(self, label: str) -> None:
        super().__init__()
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        label_widget = QLabel(label.upper())
        label_widget.setObjectName("eyebrow")
        self.value = QLabel("—")
        self.value.setObjectName("metric")
        self.detail = QLabel("Loading…")
        self.detail.setObjectName("muted")
        layout.addWidget(label_widget)
        layout.addWidget(self.value)
        layout.addWidget(self.detail)


class MainWindow(QMainWindow):
    def __init__(self, store: ProjectStore) -> None:
        super().__init__()
        self.store = store
        self.servers = ServerManager(self)
        self.servers.output.connect(self._append_output)
        self.servers.changed.connect(self._server_changed)
        self.network = QNetworkAccessManager(self)
        self.setWindowTitle("DevDock — Local developer workspace")
        self.resize(1160, 720)
        self.setMinimumSize(880, 560)
        self.setStyleSheet(DARK_STYLE)
        self._build_ui()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)
        self.refresh()

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = self._sidebar()
        toggle = QPushButton("☰")
        toggle.setToolTip("Toggle sidebar")
        toggle.clicked.connect(lambda: sidebar.setVisible(not sidebar.isVisible()))
        layout.addWidget(toggle, alignment=Qt.AlignTop)
        layout.addWidget(sidebar)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._dashboard())
        self.pages.addWidget(self._ports_page())
        self.pages.addWidget(self._projects_page())
        self.pages.addWidget(self._terminal_page())
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        self.statusBar().showMessage("Local-only monitoring · refreshes every 2 seconds")

    def _sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 20, 14, 14)
        brand = QLabel("DevDock")
        brand.setObjectName("brand")
        subtitle = QLabel("LOCAL WORKSPACE")
        subtitle.setObjectName("eyebrow")
        layout.addWidget(brand)
        layout.addWidget(subtitle)
        layout.addSpacing(25)
        self.dashboard_button = self._nav_button("◈  Dashboard", 0)
        self.ports_button = self._nav_button("◉  Port Manager", 1)
        self.projects_button = self._nav_button("▣  Projects", 2)
        layout.addWidget(self.dashboard_button)
        layout.addWidget(self.ports_button)
        layout.addWidget(self.projects_button)
        self.terminal_button = self._nav_button("⌘  Output", 3)
        layout.addWidget(self.terminal_button)
        layout.addStretch()
        safety = QLabel("STAGE 3\nLocal server management")
        safety.setObjectName("eyebrow")
        layout.addWidget(safety)
        self.dashboard_button.setChecked(True)
        return sidebar

    def _nav_button(self, text: str, page: int) -> QPushButton:
        button = QPushButton(text)
        button.setCheckable(True)
        button.clicked.connect(lambda: self._select_page(page))
        return button

    def _select_page(self, page: int) -> None:
        self.pages.setCurrentIndex(page)
        self.dashboard_button.setChecked(page == 0)
        self.ports_button.setChecked(page == 1)
        self.projects_button.setChecked(page == 2)
        self.terminal_button.setChecked(page == 3)
        if page == 2:
            self._refresh_projects()

    def _content_header(self, title: str, description: str) -> QVBoxLayout:
        header = QVBoxLayout()
        title_label = QLabel(title)
        title_label.setObjectName("pageTitle")
        description_label = QLabel(description)
        description_label.setObjectName("muted")
        header.addWidget(title_label)
        header.addWidget(description_label)
        return header

    def _dashboard(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 24)
        layout.setSpacing(18)
        layout.addLayout(self._content_header("Dashboard", "A local snapshot of the machine supporting your development work."))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        self.cpu_card, self.memory_card = MetricCard("CPU usage"), MetricCard("Memory")
        self.listeners_card, self.projects_card = MetricCard("Listening ports"), MetricCard("Registered projects")
        for index, card in enumerate((self.cpu_card, self.memory_card, self.listeners_card, self.projects_card)):
            grid.addWidget(card, 0, index)
        layout.addLayout(grid)
        notice = QFrame()
        notice.setObjectName("card")
        notice_layout = QVBoxLayout(notice)
        heading = QLabel("Development servers")
        heading.setObjectName("metric")
        message = QLabel("Configure and run local development commands from Projects. DevDock controls only the servers it launches.")
        message.setWordWrap(True)
        message.setObjectName("muted")
        notice_layout.addWidget(heading)
        notice_layout.addWidget(message)
        layout.addWidget(notice)
        layout.addStretch()
        return page

    def _ports_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 24)
        layout.setSpacing(18)
        header_row = QHBoxLayout()
        header_row.addLayout(self._content_header("Port Manager", "Listening TCP/UDP endpoints detected on this computer. Process data may be unavailable for protected processes."))
        refresh_button = QPushButton("Refresh now")
        refresh_button.setObjectName("iconButton")
        refresh_button.clicked.connect(self.refresh)
        header_row.addWidget(refresh_button, alignment=Qt.AlignTop)
        layout.addLayout(header_row)
        self.port_table = QTableWidget(0, 7)
        self.port_table.setHorizontalHeaderLabels(["Port", "Protocol", "Address", "Process", "PID", "Dev hint", "Project"])
        self.port_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.port_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.port_table.verticalHeader().setVisible(False)
        self.port_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.port_table, 1)
        info = QLabel("Listeners are informational. Open a verified server from its project controls.")
        info.setObjectName("muted")
        layout.addWidget(info)
        return page

    def _projects_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 24)
        layout.setSpacing(18)
        header_row = QHBoxLayout()
        header_row.addLayout(self._content_header(
            "Projects", "Register local folders and review a compact, read-only Git summary."
        ))
        add_button = QPushButton("Add folder")
        add_button.setObjectName("iconButton")
        add_button.clicked.connect(self._add_project)
        remove_button = QPushButton("Remove selected")
        remove_button.clicked.connect(self._remove_project)
        header_row.addWidget(add_button, alignment=Qt.AlignTop)
        header_row.addWidget(remove_button, alignment=Qt.AlignTop)
        layout.addLayout(header_row)
        self.project_table = QTableWidget(0, 6)
        self.project_table.setHorizontalHeaderLabels(["Project", "Path", "Git branch", "Changes", "Port", "Server"])
        self.project_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.project_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.project_table.setSelectionMode(QTableWidget.SingleSelection)
        self.project_table.verticalHeader().setVisible(False)
        self.project_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.project_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.project_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.project_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.project_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.project_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        layout.addWidget(self.project_table, 1)
        actions = QHBoxLayout()
        for label, callback in (("Configure", self._configure_project), ("Start", self._start_project),
                                ("Stop", self._stop_project), ("Restart", self._restart_project),
                                ("Open in Browser", self._open_browser), ("Open in VS Code", self._open_editor)):
            button = QPushButton(label)
            button.setObjectName("iconButton")
            button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)
        info = QLabel("Select a project to configure and manage its development server.")
        info.setObjectName("muted")
        layout.addWidget(info)
        return page

    def _terminal_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 24)
        layout.addLayout(self._content_header("Server output", "Live output from servers launched by DevDock. Output is kept in memory only."))
        self.output_view = QTextEdit()
        self.output_view.setReadOnly(True)
        self.output_view.document().setMaximumBlockCount(5000)
        layout.addWidget(self.output_view)
        clear = QPushButton("Clear output")
        clear.setObjectName("iconButton")
        clear.clicked.connect(self.output_view.clear)
        layout.addWidget(clear, alignment=Qt.AlignLeft)
        return page

    def _append_output(self, project_id: int, text: str, error: bool) -> None:
        if not text:
            return
        cursor = self.output_view.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#f87171" if error else "#e5e7eb"))
        for line in text.splitlines():
            cursor.insertText(f"[{datetime.now():%H:%M:%S}] [project {project_id}] {line}\n", fmt)
        self.output_view.setTextCursor(cursor)

    def _server_changed(self, project_id: int) -> None:
        if hasattr(self, "project_table"):
            for row in range(self.project_table.rowCount()):
                item = self.project_table.item(row, 0)
                if item and item.data(Qt.UserRole) == project_id:
                    self.project_table.setItem(row, 5, QTableWidgetItem(self.servers.state(project_id)))

    def _selected_project(self):
        row = self.project_table.currentRow()
        item = self.project_table.item(row, 0) if row >= 0 else None
        if item:
            return next((p for p in self.store.list() if p.id == item.data(Qt.UserRole)), None)
        QMessageBox.information(self, "Select a project", "Select a project first.")
        return None

    def _configure_project(self) -> None:
        project = self._selected_project()
        if not project:
            return
        command, ok = QInputDialog.getText(self, "Development command", "Command (runs in the project folder):", text=project.command)
        if not ok:
            return
        port, ok = QInputDialog.getInt(self, "Local port", "Expected TCP port (0 means unspecified):", project.port or 0, 0, 65535)
        if ok:
            self.store.configure(project.id, command, port or None)
            self._refresh_projects()

    def _start_project(self) -> None:
        project = self._selected_project()
        if project:
            error = self.servers.start(project)
            if error:
                QMessageBox.warning(self, "Server not started", error)

    def _confirm_stop(self, project) -> bool:
        return QMessageBox.question(self, "Stop development server", f"Stop the DevDock-launched server and its child processes for {project.path.name}?") == QMessageBox.Yes

    def _stop_project(self) -> None:
        project = self._selected_project()
        if project and project.id in self.servers.processes and self._confirm_stop(project):
            self.servers.stop(project.id)

    def _restart_project(self) -> None:
        project = self._selected_project()
        if project and project.id in self.servers.processes and self._confirm_stop(project):
            self.servers.stop(project.id, project)
        elif project and project.id not in self.servers.processes:
            self._start_project()

    def _open_editor(self) -> None:
        project = self._selected_project()
        if not project:
            return
        code = shutil.which("code.cmd") or shutil.which("code")
        if code and code.lower().endswith((".cmd", ".bat")):
            started = QProcess.startDetached(os.environ.get("COMSPEC", "cmd.exe"), ["/d", "/c", code, str(project.path)])[0]
        else:
            started = bool(code) and QProcess.startDetached(code, [str(project.path)])[0]
        if not started:
            QMessageBox.warning(self, "VS Code unavailable", "Could not start VS Code. Ensure its 'code' command is on PATH.")

    def _open_browser(self) -> None:
        project = self._selected_project()
        if not project or not project.port:
            return
        listeners = list_listeners()
        owned = any(item.port == project.port and item.protocol == "TCP" and self.servers.owns_pid(project.id, item.pid) for item in listeners)
        if not owned:
            QMessageBox.warning(self, "Server not verified", "No DevDock-owned listener was identified on this project's configured port.")
            return
        url = QUrl(f"http://127.0.0.1:{project.port}/")
        request = QNetworkRequest(url)
        request.setTransferTimeout(3000)
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        reply = self.network.get(request)
        reply.finished.connect(lambda: self._browser_verified(reply, url, project))

    def _browser_verified(self, reply, url: QUrl, project) -> None:
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        reply.deleteLater()
        owned = any(item.port == project.port and item.protocol == "TCP" and self.servers.owns_pid(project.id, item.pid) for item in list_listeners())
        if status and owned:
            QDesktopServices.openUrl(url)
        else:
            QMessageBox.warning(self, "Server not verified", "The local server did not return a verifiable HTTP response.")

    def _add_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose a project folder")
        if not folder:
            return
        try:
            self.store.add(Path(folder))
        except ValueError as error:
            QMessageBox.warning(self, "Project not added", str(error))
            return
        self.refresh()

    def _remove_project(self) -> None:
        row = self.project_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "No project selected", "Select a registered project to remove it from DevDock.")
            return
        item = self.project_table.item(row, 0)
        if item is None:
            return
        if int(item.data(Qt.UserRole)) in self.servers.processes:
            QMessageBox.warning(self, "Server running", "Stop the server before removing this project.")
            return
        self.store.remove(int(item.data(Qt.UserRole)))
        self.refresh()

    @staticmethod
    def _git_text(git_status: GitStatus) -> tuple[str, str]:
        if git_status.error:
            return ("Unavailable", git_status.error)
        if not git_status.is_repository:
            return ("Not a repository", "—")
        return (git_status.branch or "—", str(git_status.changed_files))

    def _refresh_projects(self) -> None:
        selected = self.project_table.item(self.project_table.currentRow(), 0) if self.project_table.currentRow() >= 0 else None
        selected_id = selected.data(Qt.UserRole) if selected else None
        projects = self.store.list()
        self.project_table.setRowCount(len(projects))
        for row, project in enumerate(projects):
            git_status = status_for(project.path)
            branch, changes = self._git_text(git_status)
            values = (project.path.name or str(project.path), str(project.path), branch, changes, str(project.port or "—"), self.servers.state(project.id))
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, project.id)
                if column == 3:
                    item.setTextAlignment(Qt.AlignCenter)
                self.project_table.setItem(row, column, item)
            if project.id == selected_id:
                self.project_table.selectRow(row)

    def refresh(self) -> None:
        snapshot = read_resources()
        listeners = list_listeners()
        self.cpu_card.value.setText(f"{snapshot.cpu_percent:.0f}%")
        self.cpu_card.detail.setText(f"Uptime {snapshot.uptime}")
        self.memory_card.value.setText(f"{snapshot.memory_percent:.0f}%")
        self.memory_card.detail.setText(f"{snapshot.memory_used_gb:.1f} / {snapshot.memory_total_gb:.1f} GB")
        self.listeners_card.value.setText(str(len(listeners)))
        self.listeners_card.detail.setText("Active listening endpoints")
        self.projects_card.value.setText(str(self.store.count()))
        self.projects_card.detail.setText("Local project folders")
        self.port_table.setRowCount(len(listeners))
        projects = self.store.list()
        for row, listener in enumerate(listeners):
            owner = next((project.path.name for project in projects if self.servers.owns_pid(project.id, listener.pid)), "—")
            values = (str(listener.port), listener.protocol, listener.address, listener.process_name,
                      str(listener.pid) if listener.pid is not None else "—",
                      "Likely dev" if listener.likely_development else "System / other", owner)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column in (0, 4):
                    item.setTextAlignment(Qt.AlignCenter)
                self.port_table.setItem(row, column, item)

    def closeEvent(self, event) -> None:
        if self.servers.processes:
            if QMessageBox.question(self, "Stop development servers", "Stop all DevDock-launched servers and close DevDock?") != QMessageBox.Yes:
                event.ignore()
                return
            self.servers.shutdown()
        event.accept()
