from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess


@dataclass(frozen=True)
class GitStatus:
    branch: str | None
    changed_files: int
    is_repository: bool = False
    error: str | None = None


def status_for(path: Path) -> GitStatus:
    """Return a compact, read-only Git summary for *path*.

    Git is invoked without a shell and only with inspection commands.  Missing
    Git, non-repository folders, and inaccessible folders become displayable
    status values instead of exceptions in the UI.
    """
    try:
        inside = _git(path, "rev-parse", "--is-inside-work-tree")
        if inside.returncode != 0 or inside.stdout.strip() != "true":
            return GitStatus(branch=None, changed_files=0)
        branch_result = _git(path, "branch", "--show-current")
        status_result = _git(path, "status", "--porcelain=v1", "--untracked-files=normal")
        if branch_result.returncode != 0 or status_result.returncode != 0:
            return GitStatus(branch=None, changed_files=0, is_repository=True, error="Git status is unavailable.")
        changed_files = sum(1 for line in status_result.stdout.splitlines() if line)
        return GitStatus(branch=branch_result.stdout.strip() or "Detached HEAD", changed_files=changed_files, is_repository=True)
    except (OSError, subprocess.TimeoutExpired):
        return GitStatus(branch=None, changed_files=0, error="Git is unavailable.")


def _git(path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(path), *arguments],
        capture_output=True,
        text=True,
        timeout=1,
        check=False,
    )
