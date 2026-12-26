# DevDock — Stage 3

DevDock is a local Windows developer-workspace utility with a live system monitor, a local project registry, read-only Git summaries, and development server management.

## Features

- Refreshes CPU, memory, and system uptime every two seconds.
- Lists active listening ports with process name, PID, protocol, address, and a conservative "likely dev server" hint.
- Stores the local DevDock database in the user's application-data directory; no account, network service, or cloud API is used.
- Registers existing project folders in that local database without changing their contents.
- Shows the current Git branch and changed-file count for registered repositories. Git is called only with inspection commands.
- Stores a development command and optional TCP port per project. Start, stop, and restart servers from the Projects page; open projects in VS Code when its `code` command is on PATH.
- Streams server stdout and stderr into the Output page with timestamps and colored stderr. Output stays in memory and can be cleared; commands themselves may print sensitive information, so treat the display accordingly.
- Checks the configured port before launch, identifies visible listeners, and associates listeners with DevDock-owned process trees when possible. Open in Browser requires a confirmed owned listener and an HTTP response on localhost.

## Setup

The Windows Python launcher was unavailable on the development machine, so use the discovered interpreter directly (adjust the path if yours differs):

```powershell
cd DevDock
& 'C:\Users\waree\AppData\Local\Python\bin\python.exe' -m venv .venv
& .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m devdock
```

## Test

```powershell
python -m unittest discover -s tests -v
```

## Structure

`devdock/system` reads machine resources and process metadata; `devdock/network` turns system socket records into safe view models; `devdock/data` owns SQLite persistence; `devdock/git` runs bounded read-only Git inspection; and `devdock/ui` contains the PySide6 interface.

### A few concepts used here

- **Modules** split related responsibilities into small importable files. This keeps UI code from directly querying operating-system processes.
- **Dataclasses** (`Listener`) are lightweight typed records: one predictable object represents each port row.
- **Signals and slots** are Qt's event mechanism. A `QTimer` emits a timeout signal every two seconds, and the UI refresh methods respond without freezing the window.
- **SQLite** is an embedded database stored in a single file. Its schema is initialised with `CREATE TABLE IF NOT EXISTS`, so starting DevDock is safe repeatedly.

## Development server management

Select a project, choose **Configure**, enter a command such as `npm run dev` or `python main.py`, and enter its expected port (or 0 if unknown). Start it from Projects and view its output on the Output page. Stop and Restart require confirmation. Closing DevDock also asks before stopping its running servers. Commands run through the normal Windows command shell in the selected directory, with the current user's permissions and environment. Only run commands you trust.

Each launch runs under a dedicated supervisor and Windows job object. The supervisor's subprocess is separate from DevDock; its child processes remain in the job and Windows terminates the job when its supervisor exits. DevDock controls the supervisor using Qt's retained process handle instead of looking up a potentially recycled PID. A port conflict never grants permission to stop its listener. Git operations remain read-only and project removal changes only the local registry.

Qt's `QProcess` runs independently of the interface. When output arrives or a process changes state, it emits a **signal**; connected methods update the UI without waiting for the command to finish. The Output page is a log viewer, not an interactive shell. The expected port check is a snapshot, so another process can still claim a port immediately after the check. Listener ownership and browser opening may be unavailable when Windows denies process or socket inspection. Only plain HTTP on localhost is verified; HTTPS-only services are not opened by this action.
