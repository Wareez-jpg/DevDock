from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QStandardPaths


@dataclass(frozen=True)
class Project:
    id: int
    path: Path
    added_at: str
    command: str = ""
    port: int | None = None
    name: str = ""
    group: str = ""
    favorite: bool = False
    last_opened: str | None = None


@dataclass(frozen=True)
class LaunchProfile:
    id: int
    project_id: int
    name: str
    command: str
    port: int | None
    working_dir: str = "."


@dataclass(frozen=True)
class SavedTask:
    id: int
    project_id: int
    name: str
    command: str
    working_dir: str


class ProjectStore:
    """Owns the small local database of registered project folders."""

    def __init__(self, database_path: Path | None = None) -> None:
        if database_path is None:
            root = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
            database_path = root / "devdock.sqlite3"
        self.database_path = database_path

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            # Schema changes and legacy-profile copying must succeed together.
            connection.execute("BEGIN")
            connection.execute("CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, added_at TEXT NOT NULL)")
            columns = {row[1] for row in connection.execute("PRAGMA table_info(projects)")}
            if "command" not in columns:
                connection.execute("ALTER TABLE projects ADD COLUMN command TEXT NOT NULL DEFAULT ''")
            if "port" not in columns:
                connection.execute("ALTER TABLE projects ADD COLUMN port INTEGER")
            for column, declaration in (("name", "TEXT NOT NULL DEFAULT ''"), ("project_group", "TEXT NOT NULL DEFAULT ''"),
                                        ("favorite", "INTEGER NOT NULL DEFAULT 0"), ("last_opened", "TEXT")):
                if column not in columns:
                    connection.execute(f"ALTER TABLE projects ADD COLUMN {column} {declaration}")
            existing = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='launch_profiles'").fetchone()
            connection.execute("CREATE TABLE IF NOT EXISTS launch_profiles (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE, name TEXT NOT NULL, command TEXT NOT NULL DEFAULT '', port INTEGER, working_dir TEXT NOT NULL DEFAULT '.', UNIQUE(project_id, name))")
            if not existing:
                connection.execute("INSERT INTO launch_profiles (project_id, name, command, port) SELECT id, 'Default', command, port FROM projects")
            connection.execute("CREATE TABLE IF NOT EXISTS project_tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE, name TEXT NOT NULL, command TEXT NOT NULL, working_dir TEXT NOT NULL DEFAULT '.', UNIQUE(project_id, name))")

    def add(self, path: Path) -> Project:
        """Register an existing folder and return its persistent record.

        The resolved path prevents duplicate registrations through equivalent
        relative paths.  No files in the selected project are changed.
        """
        project_path = path.expanduser().resolve()
        if not project_path.is_dir():
            raise ValueError("Choose an existing folder to register as a project.")
        added_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connection() as connection:
            inserted = connection.execute(
                "INSERT OR IGNORE INTO projects (path, added_at) VALUES (?, ?)",
                (str(project_path), added_at),
            )
            row = connection.execute(
                "SELECT id, path, added_at, command, port FROM projects WHERE path = ?", (str(project_path),)
            ).fetchone()
            if inserted.rowcount:
                connection.execute("INSERT INTO launch_profiles (project_id, name) VALUES (?, 'Default')", (row[0],))
        assert row is not None
        return next(project for project in self.list() if project.id == row[0])

    def list(self) -> list[Project]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT id, path, added_at, command, port, name, project_group, favorite, last_opened FROM projects ORDER BY added_at DESC, id DESC"
            ).fetchall()
        return [Project(id=int(row[0]), path=Path(row[1]), added_at=str(row[2]), command=row[3], port=row[4], name=row[5], group=row[6], favorite=bool(row[7]), last_opened=row[8]) for row in rows]

    def configure(self, project_id: int, command: str, port: int | None) -> None:
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("Port must be between 1 and 65535.")
        with self._connection() as connection:
            connection.execute("UPDATE projects SET command = ?, port = ? WHERE id = ?", (command.strip(), port, project_id))
            connection.execute("UPDATE launch_profiles SET command = ?, port = ? WHERE project_id = ? AND name = 'Default'", (command.strip(), port, project_id))

    def update_project(self, project_id: int, name: str, group: str, favorite: bool) -> None:
        with self._connection() as connection:
            connection.execute("UPDATE projects SET name=?, project_group=?, favorite=? WHERE id=?", (name.strip(), group.strip(), int(favorite), project_id))

    def mark_opened(self, project_id: int) -> None:
        with self._connection() as connection:
            connection.execute("UPDATE projects SET last_opened=? WHERE id=?", (datetime.now(timezone.utc).isoformat(timespec="microseconds"), project_id))

    def profiles(self, project_id: int) -> list[LaunchProfile]:
        with self._connection() as connection:
            rows = connection.execute("SELECT id, project_id, name, command, port, working_dir FROM launch_profiles WHERE project_id=? ORDER BY id", (project_id,)).fetchall()
        return [LaunchProfile(*row) for row in rows]

    def save_profile(self, project_id: int, name: str, command: str, port: int | None, working_dir: str = ".", profile_id: int | None = None) -> int:
        name = name.strip()
        if not name:
            raise ValueError("Profile name cannot be empty.")
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("Port must be between 1 and 65535.")
        project = next((p for p in self.list() if p.id == project_id), None)
        if project is None:
            raise ValueError("Project no longer exists.")
        relative = Path(working_dir.strip() or ".")
        if relative.is_absolute():
            raise ValueError("Working folder must be relative to the project.")
        resolved = (project.path / relative).resolve()
        if not resolved.is_relative_to(project.path.resolve()) or not resolved.is_dir():
            raise ValueError("Working folder must be an existing folder inside the project.")
        try:
            with self._connection() as connection:
                if profile_id is None:
                    cursor = connection.execute("INSERT INTO launch_profiles (project_id,name,command,port,working_dir) VALUES (?,?,?,?,?)", (project_id, name, command.strip(), port, str(relative)))
                    return int(cursor.lastrowid)
                cursor = connection.execute("UPDATE launch_profiles SET name=?, command=?, port=?, working_dir=? WHERE id=? AND project_id=?", (name, command.strip(), port, str(relative), profile_id, project_id))
                if cursor.rowcount != 1:
                    raise ValueError("Profile no longer exists.")
                return profile_id
        except sqlite3.IntegrityError as error:
            raise ValueError("A profile with that name already exists.") from error

    def remove_profile(self, project_id: int, profile_id: int) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM launch_profiles WHERE id=? AND project_id=?", (profile_id, project_id))

    def tasks(self, project_id: int) -> list[SavedTask]:
        with self._connection() as connection:
            rows = connection.execute("SELECT id, project_id, name, command, working_dir FROM project_tasks WHERE project_id=? ORDER BY name COLLATE NOCASE, id", (project_id,)).fetchall()
        return [SavedTask(*row) for row in rows]

    def save_task(self, project_id: int, name: str, command: str, working_dir: str = ".", task_id: int | None = None) -> int:
        name, command = name.strip(), command.strip()
        if not name or not command:
            raise ValueError("Task name and command are required.")
        project = next((p for p in self.list() if p.id == project_id), None)
        if not project:
            raise ValueError("Project no longer exists.")
        relative = Path(working_dir.strip() or ".")
        if relative.is_absolute() or not (project.path / relative).resolve().is_relative_to(project.path.resolve()) or not (project.path / relative).is_dir():
            raise ValueError("Working folder must be an existing folder inside the project.")
        try:
            with self._connection() as connection:
                if task_id is None:
                    result = connection.execute("INSERT INTO project_tasks (project_id, name, command, working_dir) VALUES (?, ?, ?, ?)", (project_id, name, command, str(relative)))
                    return int(result.lastrowid)
                result = connection.execute("UPDATE project_tasks SET name=?, command=?, working_dir=? WHERE id=? AND project_id=?", (name, command, str(relative), task_id, project_id))
                if result.rowcount != 1:
                    raise ValueError("Task no longer exists.")
                return task_id
        except sqlite3.IntegrityError as error:
            raise ValueError("A task with that name already exists.") from error

    def remove_task(self, project_id: int, task_id: int) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM project_tasks WHERE id=? AND project_id=?", (task_id, project_id))

    def remove(self, project_id: int) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    def count(self) -> int:
        with self._connection() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM projects").fetchone()[0])

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.database_path)
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
