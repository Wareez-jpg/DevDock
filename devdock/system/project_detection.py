"""Conservative, read-only project detection; suggestions are never executed."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Suggestion:
    kind: str
    command: str
    port: int | None
    working_dir: str
    reason: str


def detect_projects(root: Path) -> list[Suggestion]:
    """Inspect the root and immediate child folders, excluding generated folders."""
    if not root.is_dir():
        return []
    folders = [root]
    try:
        folders += sorted((p for p in root.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith(".") and p.name not in {"node_modules", "venv", "__pycache__", "dist", "build"}), key=lambda p: p.name.casefold())
    except OSError:
        pass
    suggestions = []
    for folder in folders:
        relative = str(folder.relative_to(root)) or "."
        package = folder / "package.json"
        if package.is_file():
            try:
                data = json.loads(package.read_text(encoding="utf-8-sig"))
                if not isinstance(data, dict):
                    data = {}
            except (OSError, ValueError, UnicodeError):
                data = {}
            deps = {}
            for key in ("dependencies", "devDependencies"):
                if isinstance(data.get(key), dict):
                    deps.update(data[key])
            kinds = [label for key, label in (("react", "React"), ("vite", "Vite"), ("next", "Next.js")) if key in deps]
            kind = ", ".join(kinds) if kinds else "Node.js"
            scripts = data.get("scripts", {})
            if not isinstance(scripts, dict):
                scripts = {}
            script = next((key for key in ("dev", "start") if isinstance(scripts.get(key), str) and scripts[key].strip()), None)
            command = f"npm run {script}" if script else ""
            script_text = scripts[script] if script else ""
            match = re.search(r"(?:^|\s)--port(?:=|\s+)(\d{1,5})(?=\s|$)", script_text)
            detected_port = int(match.group(1)) if match and 1 <= int(match.group(1)) <= 65535 else None
            port_note = f"Port {detected_port} found in script; confirm it." if detected_port else "Port must be confirmed."
            suggestions.append(Suggestion(kind, command, detected_port, relative, f"package.json{' script ' + script if script else '; no dev/start script found'}. {port_note}"))
        python_files = [name for name in ("manage.py", "app.py", "main.py") if (folder / name).is_file()]
        if python_files or any((folder / name).is_file() for name in ("pyproject.toml", "requirements.txt", "Pipfile")):
            entry = python_files[0] if len(python_files) == 1 and python_files[0] != "manage.py" else None
            suggestions.append(Suggestion("Python", f"python {entry}" if entry else "", None, relative, "Python files found. Confirm the entry point and port."))
        if (folder / "index.html").is_file() and not package.is_file():
            suggestions.append(Suggestion("Static HTML", "python -m http.server 8000 --bind 127.0.0.1", 8000, relative, "index.html found. Port 8000 is a suggested choice."))
    return suggestions
