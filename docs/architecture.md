# Developer architecture notes

DevDock is a Windows application written in Python. `devdock.app` creates the Qt application, initializes the local project store and opens the main window.

- `devdock/ui` contains the PySide6 windows, dialogs and task workspace. Qt signals connect process events to interface updates.
- `devdock/data` owns the SQLite project registry, launch profiles, saved tasks and schema migration. SQLite stores data in a local application-data directory.
- `devdock/system` reads resource and process information, detects project configuration, opens native terminals and supervises launched servers and tasks.
- `devdock/network` translates socket records into listener information for the interface.
- `devdock/git` uses bounded, read-only Git commands to obtain repository summaries.

Dataclasses provide structured records for projects, profiles and task runs. `QProcess` runs commands asynchronously, while signals notify the interface when output arrives or a process changes state. A Windows job-object supervisor groups each managed process with its children so DevDock can clean up its own process trees. Native interactive terminals are separate windows and are not managed as tasks.

Tests in `tests` use temporary databases and projects. Run them with the command in the [README](../README.md#testing-and-roadmap).
