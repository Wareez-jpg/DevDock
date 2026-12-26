from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMainWindow, QMessageBox, QPushButton, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView)

from devdock.data.projects import ProjectStore
from devdock.git.status import GitStatus, status_for
from devdock.network.listeners import list_listeners
from devdock.system.resources import read_resources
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
        for text in ("⌘  Terminal  · Later stage",):
            button = QPushButton(text)
            button.setEnabled(False)
            layout.addWidget(button)
        layout.addStretch()
        safety = QLabel("STAGE 2\nLocal projects · read-only Git")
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
        heading = QLabel("Stage 2 safety boundary")
        heading.setObjectName("metric")
        message = QLabel("Projects are registered only in DevDock's local database. Git inspection is read-only; DevDock does not alter repositories, terminate processes, or launch shells.")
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
        self.port_table = QTableWidget(0, 6)
        self.port_table.setHorizontalHeaderLabels(["Port", "Protocol", "Address", "Process", "PID", "Dev hint"])
        self.port_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.port_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.port_table.verticalHeader().setVisible(False)
        self.port_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.port_table, 1)
        info = QLabel("Informational only — no server-opening or process-stopping actions are enabled.")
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
        self.project_table = QTableWidget(0, 4)
        self.project_table.setHorizontalHeaderLabels(["Project", "Path", "Git branch", "Changes"])
        self.project_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.project_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.project_table.setSelectionMode(QTableWidget.SingleSelection)
        self.project_table.verticalHeader().setVisible(False)
        self.project_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.project_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.project_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.project_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        layout.addWidget(self.project_table, 1)
        info = QLabel("Adding or removing a folder only updates DevDock's local registry. Git data refreshes every two seconds.")
        info.setObjectName("muted")
        layout.addWidget(info)
        return page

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
        projects = self.store.list()
        self.project_table.setRowCount(len(projects))
        for row, project in enumerate(projects):
            git_status = status_for(project.path)
            branch, changes = self._git_text(git_status)
            values = (project.path.name or str(project.path), str(project.path), branch, changes)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, project.id)
                if column == 3:
                    item.setTextAlignment(Qt.AlignCenter)
                self.project_table.setItem(row, column, item)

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
        for row, listener in enumerate(listeners):
            values = (str(listener.port), listener.protocol, listener.address, listener.process_name,
                      str(listener.pid) if listener.pid is not None else "—",
                      "Likely dev" if listener.likely_development else "System / other")
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column in (0, 4):
                    item.setTextAlignment(Qt.AlignCenter)
                self.port_table.setItem(row, column, item)
        if self.pages.currentIndex() == 2:
            self._refresh_projects()
