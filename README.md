# DevDock — Stage 2

DevDock is a local Windows developer-workspace utility. This stage provides a native dark-mode desktop shell, a live system monitor, a **read-only** view of TCP/UDP listeners, and a local project registry with read-only Git summaries.

## What Stage 2 does

- Refreshes CPU, memory, and system uptime every two seconds.
- Lists active listening ports with process name, PID, protocol, address, and a conservative "likely dev server" hint.
- Stores the local DevDock database in the user's application-data directory; no account, network service, or cloud API is used.
- Registers existing project folders in that local database without changing their contents.
- Shows the current Git branch and changed-file count for registered repositories. Git is called only with inspection commands.
- Keeps terminal and process-control work for later stages. It never stops a process, launches a shell, or changes a repository.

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

## Safety

The Stage 2 port page is informational. Adding or removing a project only changes DevDock's local SQLite registry. It has no terminate, restart, shell, environment-variable display, or Git-writing capability. Access-denied processes are shown as unavailable rather than bypassed.
