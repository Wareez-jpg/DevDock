"""Locate and open real interactive Windows consoles without shell interpolation."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def available_terminals() -> dict[str, str]:
    if sys.platform != "win32":
        return {}
    found = {}
    for label, executable in (("PowerShell", "pwsh.exe"), ("Windows PowerShell", "powershell.exe"), ("Command Prompt", "cmd.exe")):
        path = shutil.which(executable)
        if path:
            found[label] = path
    git = shutil.which("git.exe")
    candidates = []
    if git:
        candidates.append(Path(git).resolve().parent.parent / "bin" / "bash.exe")
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if os.environ.get(variable):
            base = Path(os.environ[variable])
            candidates.extend((base / "Git" / "bin" / "bash.exe", base / "Programs" / "Git" / "bin" / "bash.exe"))
    bash = next((path for path in candidates if path.is_file()), None)
    if bash:
        found["Git Bash"] = str(bash)
    return found


def open_terminal(path: Path, label: str, terminals: dict[str, str] | None = None) -> None:
    available = available_terminals() if terminals is None else terminals
    executable = available.get(label)
    if not executable:
        raise ValueError("The selected terminal is not installed or could not be located.")
    if not path.is_dir():
        raise ValueError("The project folder is unavailable.")
    args = [executable]
    if label == "Git Bash":
        args += ["--noprofile", "--norc", "-i"]
    subprocess.Popen(args, cwd=str(path), creationflags=subprocess.CREATE_NEW_CONSOLE, close_fds=True)
