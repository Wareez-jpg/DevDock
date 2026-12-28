from __future__ import annotations

from pathlib import Path
from datetime import datetime
import os
import shutil

from PySide6.QtCore import QTimer, Qt, QUrl, QProcess
from PySide6.QtGui import QColor, QDesktopServices, QTextCharFormat, QTextCursor
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMessageBox, QPushButton, QStackedWidget, QInputDialog,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView, QTextEdit)

from devdock.data.projects import Project, ProjectStore
from devdock.git.status import GitStatus, status_for
from devdock.network.listeners import list_listeners
from devdock.system.resources import read_resources
from devdock.system.servers import ServerManager
from devdock.system.tasks import TaskManager
from devdock.ui.styles import DARK_STYLE
from devdock.ui.profile_dialog import ProfileDialog
from devdock.ui.task_workspace import TaskWorkspace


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
        self.tasks = TaskManager(self)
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
        self.task_workspace = TaskWorkspace(self.store, self.tasks, self)
        self.pages.addWidget(self.task_workspace)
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
        self.tasks_button = self._nav_button("⌨  Terminal & tasks", 4)
        layout.addWidget(self.tasks_button)
        layout.addStretch()
        safety = QLabel("STAGE 5\nLocal project workspaces")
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
        self.tasks_button.setChecked(page == 4)
        if page == 2:
            self._refresh_projects()
        if page == 4:
            self.task_workspace.refresh_projects()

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
        filters = QHBoxLayout()
        self.project_search = QLineEdit()
        self.project_search.setPlaceholderText("Search projects, paths or groups")
        self.project_search.textChanged.connect(self._refresh_projects)
        self.project_filter = QComboBox()
        self.project_filter.addItems(["All projects", "Favourites", "Recently opened"])
        self.project_filter.currentIndexChanged.connect(self._refresh_projects)
        self.group_filter = QComboBox()
        self.group_filter.currentIndexChanged.connect(self._refresh_projects)
        filters.addWidget(self.project_search)
        filters.addWidget(self.project_filter)
        filters.addWidget(self.group_filter)
        layout.addLayout(filters)
        self.project_table = QTableWidget(0, 7)
        self.project_table.setHorizontalHeaderLabels(["Project", "Path", "Git branch", "Changes", "Group", "Favourite", "Servers"])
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
        self.project_table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.project_table.itemSelectionChanged.connect(self._project_selection_changed)
        layout.addWidget(self.project_table, 1)
        profiles_row = QHBoxLayout()
        profiles_row.addWidget(QLabel("Launch profile"))
        self.profile_selector = QComboBox()
        profiles_row.addWidget(self.profile_selector, 1)
        for label, callback in (("Add profile", self._add_profile), ("Edit profile", self._edit_profile), ("Remove profile", self._remove_profile), ("Project settings", self._edit_project)):
            button = QPushButton(label)
            button.setObjectName("iconButton")
            button.clicked.connect(callback)
            profiles_row.addWidget(button)
        layout.addLayout(profiles_row)
        actions = QHBoxLayout()
        for label, callback in (("Start", self._start_project),
                                ("Stop", self._stop_project), ("Restart", self._restart_project),
                                ("Open in Browser", self._open_browser), ("Open in VS Code", self._open_editor)):
            button = QPushButton(label)
            button.setObjectName("iconButton")
            button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)
        info = QLabel("Select a project and profile to configure or manage a development server.")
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
        label = next((f"{project.name or project.path.name} / {profile.name}" for project in self.store.list() for profile in self.store.profiles(project.id) if profile.id == project_id), f"profile {project_id}")
        cursor = self.output_view.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#f87171" if error else "#e5e7eb"))
        for line in text.splitlines():
            cursor.insertText(f"[{datetime.now():%H:%M:%S}] [{label}] {line}\n", fmt)
        self.output_view.setTextCursor(cursor)

    def _server_changed(self, project_id: int) -> None:
        if hasattr(self, "project_table"):
            for row in range(self.project_table.rowCount()):
                item = self.project_table.item(row, 0)
                if item:
                    profiles = self.store.profiles(item.data(Qt.UserRole))
                    if any(profile.id == project_id for profile in profiles):
                        states = ", ".join(f"{p.name}: {self.servers.state(p.id)}" for p in profiles)
                        self.project_table.setItem(row, 6, QTableWidgetItem(states or "No profiles"))

    def _selected_project(self):
        row = self.project_table.currentRow()
        item = self.project_table.item(row, 0) if row >= 0 else None
        if item:
            return next((p for p in self.store.list() if p.id == item.data(Qt.UserRole)), None)
        QMessageBox.information(self, "Select a project", "Select a project first.")
        return None

    def _project_selection_changed(self) -> None:
        if not hasattr(self, "profile_selector"):
            return
        current = self.profile_selector.currentData()
        self.profile_selector.clear()
        row = self.project_table.currentRow()
        item = self.project_table.item(row, 0) if row >= 0 else None
        if item:
            for profile in self.store.profiles(item.data(Qt.UserRole)):
                self.profile_selector.addItem(f"{profile.name} · {profile.port or 'port unknown'}", profile.id)
            index = self.profile_selector.findData(current)
            if index >= 0:
                self.profile_selector.setCurrentIndex(index)

    def _selected_profile(self, project):
        profile_id = self.profile_selector.currentData()
        profile = next((p for p in self.store.profiles(project.id) if p.id == profile_id), None)
        if profile is None:
            QMessageBox.information(self, "Select a profile", "Add or select a launch profile first.")
        return profile

    def _profile_project(self, project, profile):
        return Project(id=profile.id, path=project.path / profile.working_dir, added_at=project.added_at, command=profile.command, port=profile.port)

    def _edit_project(self):
        project = self._selected_project()
        if not project:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Project settings")
        layout = QFormLayout(dialog)
        name = QLineEdit(project.name or project.path.name)
        group = QLineEdit(project.group)
        favorite = QCheckBox("Favourite")
        favorite.setChecked(project.favorite)
        layout.addRow("Display name", name)
        layout.addRow("Group", group)
        layout.addRow(favorite)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec() == QDialog.Accepted:
            self.store.update_project(project.id, name.text(), group.text(), favorite.isChecked())
            self._refresh_projects()

    def _add_profile(self):
        self._profile_dialog(False)

    def _edit_profile(self):
        self._profile_dialog(True)

    def _profile_dialog(self, edit):
        project = self._selected_project()
        if not project:
            return
        profile = self._selected_profile(project) if edit else None
        if edit and not profile:
            return
        if profile and profile.id in self.servers.processes:
            QMessageBox.warning(self, "Profile running", "Stop this profile before editing it.")
            return
        dialog = ProfileDialog(project, profile, self)
        while dialog.exec() == QDialog.Accepted:
            try:
                profile_id = self.store.save_profile(project.id, *dialog.values(), profile_id=profile.id if profile else None)
            except (ValueError, OSError) as error:
                QMessageBox.warning(self, "Cannot save profile", str(error))
                continue
            self._refresh_projects()
            self.profile_selector.setCurrentIndex(self.profile_selector.findData(profile_id))
            break

    def _remove_profile(self):
        project = self._selected_project()
        profile = self._selected_profile(project) if project else None
        if not profile:
            return
        if profile.id in self.servers.processes:
            QMessageBox.warning(self, "Profile running", "Stop this profile before removing it.")
            return
        if QMessageBox.question(self, "Remove profile", f"Remove profile {profile.name} from DevDock?") == QMessageBox.Yes:
            self.store.remove_profile(project.id, profile.id)
            self._refresh_projects()

    def _start_project(self) -> None:
        project = self._selected_project()
        if project:
            profile = self._selected_profile(project)
            if not profile:
                return
            error = self.servers.start(self._profile_project(project, profile))
            if error:
                QMessageBox.warning(self, "Server not started", error)
            else:
                self.store.mark_opened(project.id)

    def _confirm_stop(self, project, profile) -> bool:
        return QMessageBox.question(self, "Stop development server", f"Stop {project.name or project.path.name} / {profile.name} and its child processes?") == QMessageBox.Yes

    def _stop_project(self) -> None:
        project = self._selected_project()
        profile = self._selected_profile(project) if project else None
        if profile and profile.id in self.servers.processes and self._confirm_stop(project, profile):
            self.servers.stop(profile.id)

    def _restart_project(self) -> None:
        project = self._selected_project()
        profile = self._selected_profile(project) if project else None
        if profile and profile.id in self.servers.processes and self._confirm_stop(project, profile):
            self.servers.stop(profile.id, self._profile_project(project, profile))
        elif profile and profile.id not in self.servers.processes:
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
        else:
            self.store.mark_opened(project.id)

    def _open_browser(self) -> None:
        project = self._selected_project()
        profile = self._selected_profile(project) if project else None
        if not profile:
            return
        project = self._profile_project(project, profile)
        if not project.port:
            QMessageBox.information(self, "Port unknown", "Configure the profile's local port first.")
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
        self._refresh_projects()
        self.refresh()

    def _remove_project(self) -> None:
        row = self.project_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "No project selected", "Select a registered project to remove it from DevDock.")
            return
        item = self.project_table.item(row, 0)
        if item is None:
            return
        if any(profile.id in self.servers.processes for profile in self.store.profiles(int(item.data(Qt.UserRole)))):
            QMessageBox.warning(self, "Server running", "Stop the server before removing this project.")
            return
        if any(run.project_id == int(item.data(Qt.UserRole)) for run_id, run in self.tasks.runs.items() if run_id in self.tasks.processes):
            QMessageBox.warning(self, "Task running", "Stop the project's running tasks before removing it.")
            return
        self.store.remove(int(item.data(Qt.UserRole)))
        self._refresh_projects()
        self.refresh()

    @staticmethod
    def _git_text(git_status: GitStatus) -> tuple[str, str]:
        if git_status.error:
            return ("Unavailable", git_status.error)
        if not git_status.is_repository:
            return ("Not a repository", "—")
        return (git_status.branch or "—", str(git_status.changed_files))

    def _refresh_projects(self) -> None:
        if not hasattr(self, "project_table"):
            return
        selected = self.project_table.item(self.project_table.currentRow(), 0) if self.project_table.currentRow() >= 0 else None
        selected_id = selected.data(Qt.UserRole) if selected else None
        projects = self.store.list()
        current_group = self.group_filter.currentData()
        self.group_filter.blockSignals(True)
        self.group_filter.clear()
        self.group_filter.addItem("All groups", None)
        for group in sorted({p.group for p in projects if p.group}, key=str.casefold):
            self.group_filter.addItem(group, group)
        group_index = self.group_filter.findData(current_group)
        self.group_filter.setCurrentIndex(max(0, group_index))
        self.group_filter.blockSignals(False)
        group = self.group_filter.currentData()
        query = self.project_search.text().strip().casefold()
        projects = [p for p in projects if (not query or query in f"{p.name} {p.path} {p.group}".casefold())
                    and (group is None or p.group == group)
                    and (self.project_filter.currentIndex() != 1 or p.favorite)
                    and (self.project_filter.currentIndex() != 2 or p.last_opened)]
        if self.project_filter.currentIndex() == 2:
            projects.sort(key=lambda p: p.last_opened or "", reverse=True)
        else:
            projects.sort(key=lambda p: (p.group.casefold(), (p.name or p.path.name).casefold()))
        self.project_table.blockSignals(True)
        self.project_table.setRowCount(len(projects))
        for row, project in enumerate(projects):
            git_status = status_for(project.path)
            branch, changes = self._git_text(git_status)
            profiles = self.store.profiles(project.id)
            states = ", ".join(f"{p.name}: {self.servers.state(p.id)}" for p in profiles)
            values = (project.name or project.path.name or str(project.path), str(project.path), branch, changes, project.group or "—", "★" if project.favorite else "—", states or "No profiles")
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, project.id)
                if column == 3:
                    item.setTextAlignment(Qt.AlignCenter)
                self.project_table.setItem(row, column, item)
            if project.id == selected_id:
                self.project_table.selectRow(row)
        self.project_table.blockSignals(False)
        self._project_selection_changed()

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
            owner = next((f"{project.name or project.path.name} / {profile.name}" for project in projects for profile in self.store.profiles(project.id) if self.servers.owns_pid(profile.id, listener.pid)), "—")
            values = (str(listener.port), listener.protocol, listener.address, listener.process_name,
                      str(listener.pid) if listener.pid is not None else "—",
                      "Likely dev" if listener.likely_development else "System / other", owner)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column in (0, 4):
                    item.setTextAlignment(Qt.AlignCenter)
                self.port_table.setItem(row, column, item)

    def closeEvent(self, event) -> None:
        if self.servers.processes or self.tasks.processes:
            if QMessageBox.question(self, "Stop running processes", "Stop all DevDock-launched servers and tasks and close DevDock? Native terminal windows remain open.") != QMessageBox.Yes:
                event.ignore()
                return
            self.tasks.shutdown()
            self.servers.shutdown()
        event.accept()
