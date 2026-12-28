import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from devdock.data.projects import ProjectStore
from devdock.system.project_detection import detect_projects


class StageFourTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database = self.root / "registry.sqlite3"

    def tearDown(self):
        self.temp.cleanup()

    def test_migration_preserves_legacy_settings_and_is_idempotent(self):
        with closing(sqlite3.connect(self.database)) as connection:
            with connection:
                connection.execute("CREATE TABLE projects (id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, added_at TEXT NOT NULL, command TEXT NOT NULL DEFAULT '', port INTEGER)")
                connection.execute("INSERT INTO projects VALUES (1, ?, '2024', 'npm run dev', 5173)", (str(self.root),))
        store = ProjectStore(self.database)
        store.initialize()
        store.initialize()
        self.assertEqual(store.count(), 1)
        profiles = store.profiles(1)
        self.assertEqual(len(profiles), 1)
        self.assertEqual((profiles[0].name, profiles[0].command, profiles[0].port), ("Default", "npm run dev", 5173))

    def test_profiles_metadata_and_removal_do_not_touch_project(self):
        store = ProjectStore(self.database)
        store.initialize()
        project = store.add(self.root)
        (self.root / "frontend").mkdir()
        marker = self.root / "frontend" / "keep.txt"
        marker.write_text("keep", encoding="utf-8")
        store.update_project(project.id, "My app", "Web", True)
        store.mark_opened(project.id)
        profile_id = store.save_profile(project.id, "Frontend", "npm run dev", 5173, "frontend")
        self.assertEqual(len(store.profiles(project.id)), 2)
        self.assertTrue(store.list()[0].favorite)
        self.assertEqual(store.list()[0].group, "Web")
        self.assertIsNotNone(store.list()[0].last_opened)
        with self.assertRaises(ValueError):
            store.save_profile(project.id, "Bad", "cmd", None, "..")
        with self.assertRaises(ValueError):
            store.save_profile(project.id, "Frontend", "cmd", None)
        store.remove_profile(project.id, profile_id)
        store.remove(project.id)
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")
        self.assertEqual(store.profiles(project.id), [])

    def test_detects_supported_projects_without_running_commands(self):
        for name, data in (("vite", {"scripts": {"dev": "vite"}, "dependencies": {"react": "*", "vite": "*"}}),
                           ("next", {"scripts": {"dev": "next dev"}, "dependencies": {"next": "*"}}),
                           ("node", {"scripts": {"start": "node server.js"}})):
            folder = self.root / name
            folder.mkdir()
            (folder / "package.json").write_text(json.dumps(data), encoding="utf-8")
        static = self.root / "static"
        static.mkdir()
        (static / "index.html").write_text("hello", encoding="utf-8")
        python = self.root / "backend"
        python.mkdir()
        (python / "main.py").write_text("raise Exception('must not run')", encoding="utf-8")
        result = detect_projects(self.root)
        kinds = " ".join(item.kind for item in result)
        for kind in ("React", "Vite", "Next.js", "Node.js", "Python", "Static HTML"):
            self.assertIn(kind, kinds)
        self.assertEqual(next(item for item in result if item.kind == "Static HTML").port, 8000)
        self.assertEqual(next(item for item in result if item.working_dir == "vite").command, "npm run dev")
        self.assertIsNone(next(item for item in result if item.working_dir == "vite").port)

    def test_invalid_or_missing_scripts_are_not_guessed(self):
        (self.root / "package.json").write_text("{broken", encoding="utf-8")
        suggestion = detect_projects(self.root)[0]
        self.assertEqual(suggestion.command, "")
        self.assertIsNone(suggestion.port)

    def test_explicit_port_in_package_script_is_suggested(self):
        (self.root / "package.json").write_text(json.dumps({"scripts": {"dev": "vite --port 4173"}, "devDependencies": {"vite": "*"}}), encoding="utf-8")
        self.assertEqual(detect_projects(self.root)[0].port, 4173)
