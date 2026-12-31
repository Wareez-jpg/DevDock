# DevDock

DevDock is a local-first Windows desktop application for managing development projects, servers, ports and everyday tasks in one place. It helps you see what is running on your computer and return to your projects without juggling as many separate tools.

## Why I built it

While developing an e-commerce platform, I often had to start local servers, check which ports they were using and switch between terminal windows. DevDock grew from the idea of bringing those routine steps together into one workspace.

## Features

- **System monitoring:** See current CPU and memory usage, system uptime and the number of registered projects and listening endpoints.
- **Port management:** View listening TCP and UDP endpoints, process names and process IDs where available. DevDock checks a configured port for conflicts before starting a server and associates a listener with a project when ownership can be verified.
- **Project registration:** Add local project folders, give them display names and groups, mark favourites, and search or filter the list. Removing a project from DevDock does not delete its files.
- **Git inspection:** See the current branch and a count of changed files for registered Git repositories. Git inspection is read-only.
- **Development servers:** Start, stop and restart servers launched by DevDock. View their live output and open a verified local HTTP server in your browser.
- **Launch profiles:** Save multiple commands, working folders and optional ports for a project—for example, separate frontend and backend profiles. DevDock can suggest settings for common project types; review them before saving.
- **Terminal and tasks:** Open an installed PowerShell, Command Prompt or Git Bash in a separate interactive window. Save and run non-interactive tasks, such as tests or builds, with live output, exit codes and duration.

## Live demo

Visit [my portfolio](https://wareez-jpg.vercel.app/) to explore an interactive browser simulation of DevDock. The simulation is a demonstration; the actual application runs locally on Windows and manages your own projects and processes.

## Technology stack

- **Python:** Application logic and integration with Windows.
- **PySide6 and Qt:** Desktop interface, events and background process communication.
- **psutil:** System resources, processes and network listener information.
- **SQLite:** Local storage for registered projects, profiles and saved tasks.
- **Git command-line tool:** Read-only repository status information.

## Installation

### Prerequisites

- Windows and PowerShell.
- Python with `venv` and `pip`. The application has been tested in an existing Python **3.15.2** environment; a complete supported-version range has not yet been established. A fresh dependency installation with that interpreter could not find a matching PySide6 distribution from the configured package source, so fresh installation still needs verification.
- Git, available on your `PATH`, to clone the repository and use Git inspection.
- Internet access to download dependencies. Individual projects may also need tools such as Node.js or a separate Python environment.

Open PowerShell. Copy the repository's HTTPS or SSH URL from its GitHub page and run:

```powershell
$repoUrl = Read-Host "Paste the DevDock repository URL"
git clone $repoUrl DevDock
cd DevDock
python --version
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m devdock
```

The commands use the virtual environment's Python directly; you do not need to activate it or change PowerShell's execution policy. If `python` is not found, install Python and make it available on your `PATH`, then reopen PowerShell. If dependency installation reports that no compatible PySide6 distribution is available, check that your Python version and package source provide a compatible Windows distribution.

## How to use DevDock

1. **Register a project:** Open **Projects**, click **Add folder**, and select the folder containing your project. Use **Project settings** to change its display name, group or favourite status.
2. **Configure a launch profile:** Select the project and choose **Edit profile** or **Add profile**. DevDock inspects the project root and immediate child folders and may offer a suggestion. Choose **Use suggestion in fields**, review the command and working folder, and save. A working folder of `.` means the project root. Enter the server's port if you know it, or leave it unknown. Suggestions do not install dependencies or run commands.
3. **Start a server:** Select a profile and click **Start**. Open **Output** to see its output. For a simple HTML folder, the suggested command uses port `8000`; other projects may show their port in their startup output. Select the same profile to **Stop** or **Restart** it.
4. **Check ports:** Open **Port Manager** to see listening endpoints and any verified project associations. A port is the numbered connection a server uses; a conflict means another process may already be using it. For a DevDock-owned local HTTP server, **Open in Browser** is available from the project controls after verification.
5. **View Git status:** On **Projects**, check the **Git branch** and **Changes** columns. Git must be installed and the selected folder must be inside a repository.
6. **Run a saved task:** Open **Terminal & tasks**, select a project and click **Add**. Give the task a name and command, or choose a template and review it. Save it, select it and click **Run task**. Select the run to view its output, status, exit code and duration. For commands that require typing responses, use **Open terminal** instead.

### Process and privacy notes

DevDock asks for confirmation before stopping or restarting a server or stopping a task. It controls only processes it launched and supervises; a port conflict never gives it permission to stop another process. Closing DevDock asks before stopping its active servers and tasks. Native terminal windows remain open separately.

Commands run with your normal user permissions and can change project files or install packages, so run only commands you trust. Server and task output is kept in memory rather than saved by DevDock, but commands may print sensitive information. Windows may restrict access to some process details, in which case ownership or browser verification may be unavailable. The browser action verifies local HTTP, not HTTPS.

## Architecture

The `devdock` package separates the interface (`ui`), local database (`data`), system and process tools (`system`), listener discovery (`network`) and Git inspection (`git`). See [developer architecture notes](docs/architecture.md) for more detail.

## Testing and roadmap

From the repository folder, run:

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests use temporary projects for process and database checks. See [ROADMAP.md](ROADMAP.md) for completed work and planned improvements.
