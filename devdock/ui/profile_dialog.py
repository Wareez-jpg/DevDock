from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout)

from devdock.system.project_detection import detect_projects


class ProfileDialog(QDialog):
    """Edit a profile; detection only fills fields for the user to review."""

    def __init__(self, project, profile=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Launch profile")
        self.resize(520, 300)
        self.suggestions = detect_projects(project.path)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(profile.name if profile else "")
        self.command = QLineEdit(profile.command if profile else "")
        self.working_dir = QLineEdit(profile.working_dir if profile else ".")
        self.port = QSpinBox()
        self.port.setRange(0, 65535)
        self.port.setSpecialValueText("Unknown")
        self.port.setValue(profile.port or 0 if profile else 0)
        form.addRow("Profile name", self.name)
        form.addRow("Command", self.command)
        form.addRow("Working folder (relative)", self.working_dir)
        form.addRow("Expected port", self.port)
        self.detection = QComboBox()
        for suggestion in self.suggestions:
            self.detection.addItem(f"{suggestion.kind} — {suggestion.working_dir} — {suggestion.reason}")
        if not self.suggestions:
            self.detection.addItem("No supported project configuration detected")
        form.addRow("Detected", self.detection)
        layout.addLayout(form)
        use = QPushButton("Use suggestion in fields")
        use.setEnabled(bool(self.suggestions))
        use.clicked.connect(self._use_suggestion)
        layout.addWidget(use)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _use_suggestion(self):
        suggestion = self.suggestions[self.detection.currentIndex()]
        self.command.setText(suggestion.command)
        self.working_dir.setText(suggestion.working_dir)
        self.port.setValue(suggestion.port or 0)
        if not self.name.text().strip():
            self.name.setText(suggestion.kind)

    def _accept(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "Profile name", "Enter a profile name.")
            return
        self.accept()

    def values(self):
        return self.name.text(), self.command.text(), self.port.value() or None, self.working_dir.text()
