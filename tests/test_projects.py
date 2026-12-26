import tempfile
import unittest
from pathlib import Path

from devdock.data.projects import ProjectStore


class ProjectStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.store = ProjectStore(self.root / "devdock.sqlite3")
        self.store.initialize()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_add_lists_and_removes_a_project(self):
        project_path = self.root / "sample-project"
        project_path.mkdir()
        project = self.store.add(project_path)
        self.assertEqual(self.store.count(), 1)
        self.assertEqual(self.store.list(), [project])
        self.store.remove(project.id)
        self.assertEqual(self.store.list(), [])

    def test_add_is_idempotent_for_the_same_folder(self):
        project_path = self.root / "sample-project"
        project_path.mkdir()
        first = self.store.add(project_path)
        second = self.store.add(project_path)
        self.assertEqual(first.id, second.id)
        self.assertEqual(self.store.count(), 1)

    def test_add_rejects_a_missing_folder(self):
        with self.assertRaises(ValueError):
            self.store.add(self.root / "missing")
