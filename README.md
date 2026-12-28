# DevDock — Stage 5

DevDock is a local Windows developer-workspace utility with a live system monitor, a local project registry, read-only Git summaries, and development server management.

## Features

- Refreshes CPU, memory, and system uptime every two seconds.
- Lists active listening ports with process name, PID, protocol, address, and a conservative "likely dev server" hint.
- Stores the local DevDock database in the user's application-data directory; no account, network service, or cloud API is used.
- Registers existing project folders in that local database without changing their contents.
- Shows the current Git branch and changed-file count for registered repositories. Git is called only with inspection commands.
- Stores multiple named launch profiles per project, each with a command, relative working folder and optional TCP port. Start, stop, and restart profiles independently; open projects in VS Code when its `code` command is on PATH.
- Detects common project types from local files and offers editable command suggestions. Supports project display names, groups, favourites, recent activity, search and filtering.
- Opens installed PowerShell, Command Prompt or Git Bash in a native interactive window for a selected project. Saves reusable non-interactive tasks with live output, exit codes and duration.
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

Add a project folder, select its row and choose **Add profile** or **Edit profile**. DevDock inspects the root and immediate child folders for `package.json`, Python project markers and `index.html`; choose a detected item and **Use suggestion in fields** to review it. Save only after checking the command, working folder and port. Detection does not install dependencies or run commands; scripts and Python entry points may require manual adjustment. An unknown port can be left as 0. The static HTML suggestion uses port 8000 as a choice, not a discovered value. For other projects, check the server output or project documentation for the port.

The working folder is relative to the registered project; use `.` for the root, or e.g. `frontend` and `backend` for separate profiles. Choose a profile in the selector before using Start, Stop, Restart or Open in Browser. Profiles can run simultaneously. Project settings change the display name, group and favourite flag only; files are never renamed or moved. Recent activity records a successful launch request or opening in VS Code, and can be filtered alongside favourites and groups. Existing Stage 3 commands are migrated into a Default profile automatically.

Start a profile from Projects and view its output on the Output page. Stop and Restart require confirmation. Closing DevDock also asks before stopping its running servers. Commands run through the normal Windows command shell in the selected directory, with the current user's permissions and environment. Only run commands you trust.

Each launch runs under a dedicated supervisor and Windows job object. The supervisor's subprocess is separate from DevDock; its child processes remain in the job and Windows terminates the job when its supervisor exits. DevDock controls the supervisor using Qt's retained process handle instead of looking up a potentially recycled PID. A port conflict never grants permission to stop its listener. Git operations remain read-only and project removal changes only the local registry.

Qt's `QProcess` runs independently of the interface. When output arrives or a process changes state, it emits a **signal**; connected methods update the UI without waiting for the command to finish. The Output page is a log viewer, not an interactive shell. The expected port check is a snapshot, so another process can still claim a port immediately after the check. Listener ownership and browser opening may be unavailable when Windows denies process or socket inspection. Only plain HTTP on localhost is verified; HTTPS-only services are not opened by this action.

See [ROADMAP.md](ROADMAP.md) for the remaining stages. A SQLite migration adds columns and a profile table to an existing registry; it copies the former command and port once and does not alter project files. Python dataclasses define the records passed between storage, detection and the interface.

## Terminal and tasks

Open **Terminal & tasks**, select a registered project, choose an available shell and click **Open terminal**. PowerShell, Windows PowerShell, Command Prompt and Git Bash appear when DevDock locates them. **Refresh shells** checks again after installation. These are real native console windows, not embedded terminal emulators; they start in the project root and remain open independently when DevDock closes. Close them in their own windows.

Use **Add** to create a reusable task. Choose an optional template for npm install, npm test, npm build or Python unittest, then review its command and set a working folder relative to the project. Task definitions are stored locally in SQLite. Selecting **Run task** executes the saved command with the current user's permissions using the Windows command shell, with no interactive input. Running a task can change project files or install packages; only run commands you trust. Use a native terminal for interactive programs.

The run list shows each independent execution, its status, exit code and elapsed time. Select a run to see its stdout and stderr; red text identifies stderr. **Stop selected task** asks before terminating that DevDock-owned process tree. Task output and run history are in memory only, output can be cleared, and each run's retained output is limited to 200,000 characters. Closing DevDock asks before stopping its active servers and tasks. Task output can contain sensitive information printed by the command, so take care when sharing the screen.

Each task uses `QProcess` signals to stream output asynchronously. A monotonic clock measures elapsed time independently of wall-clock changes, while the existing Windows job-object supervisor contains child processes. The task's exit code is available once it finishes; a stopped or failed-to-start run has no normal exit code.
