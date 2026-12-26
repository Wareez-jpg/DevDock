import subprocess
import tempfile
import unittest
from pathlib import Path

from devdock.git.status import status_for


class GitStatusTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_non_repository_has_no_branch_or_changes(self):
        status = status_for(self.root)
        self.assertFalse(status.is_repository)
        self.assertIsNone(status.branch)
        self.assertEqual(status.changed_files, 0)

    def test_repository_reports_branch_and_changed_files(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "new-file.txt").write_text("content", encoding="utf-8")
        status = status_for(self.root)
        self.assertTrue(status.is_repository)
        self.assertIsNotNone(status.branch)
        self.assertEqual(status.changed_files, 1)
