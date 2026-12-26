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
            connection.execute("CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, added_at TEXT NOT NULL)")
            columns = {row[1] for row in connection.execute("PRAGMA table_info(projects)")}
            if "command" not in columns:
                connection.execute("ALTER TABLE projects ADD COLUMN command TEXT NOT NULL DEFAULT ''")
            if "port" not in columns:
                connection.execute("ALTER TABLE projects ADD COLUMN port INTEGER")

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
            connection.execute(
                "INSERT OR IGNORE INTO projects (path, added_at) VALUES (?, ?)",
                (str(project_path), added_at),
            )
            row = connection.execute(
                "SELECT id, path, added_at, command, port FROM projects WHERE path = ?", (str(project_path),)
            ).fetchone()
        assert row is not None
        return Project(id=int(row[0]), path=Path(row[1]), added_at=str(row[2]), command=row[3], port=row[4])

    def list(self) -> list[Project]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT id, path, added_at, command, port FROM projects ORDER BY added_at DESC, id DESC"
            ).fetchall()
        return [Project(id=int(row[0]), path=Path(row[1]), added_at=str(row[2]), command=row[3], port=row[4]) for row in rows]

    def configure(self, project_id: int, command: str, port: int | None) -> None:
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("Port must be between 1 and 65535.")
        with self._connection() as connection:
            connection.execute("UPDATE projects SET command = ?, port = ? WHERE id = ?", (command.strip(), port, project_id))

    def remove(self, project_id: int) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    def count(self) -> int:
        with self._connection() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM projects").fetchone()[0])

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.database_path)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
