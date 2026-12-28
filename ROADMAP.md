# DevDock roadmap

DevDock is a local-first Windows workspace built with Python, PySide6, psutil, SQLite and Git. Work advances one stage at a time; release publication requires approval.

## Existing foundation (Stages 1–3)

- [x] Local project registry and dashboard with current CPU, memory and listener information.
- [x] Read-only Git branch and change summary.
- [x] DevDock-owned development server launch, output, stop and restart, and port conflict checks.
- [x] Local HTTP browser verification and VS Code opening controls.

## Stage 4 — Project management and workspaces

- [x] Detect React, Vite, Next.js, Node.js, Python and static HTML from local project files; offer reviewable suggestions.
- [x] Store multiple independently controlled launch profiles, including a relative working folder and optional port.
- [x] Add project display names, groups, favourites, recent activity, search and filters.
- [x] Migrate existing settings and preserve project files.

## Stage 5 — Terminal and task runner

- [x] Project terminal workspace using installed PowerShell, Command Prompt and Git Bash in native windows.
- [x] Reusable install, test and build task templates, live output, exit codes and duration.
- [x] Multiple independent tasks; use native terminals for interactive work.

## Stage 6 — Git management

- [ ] Branch, history, modified/staged files, tracking status and readable diffs.
- [ ] User-controlled staging and committing with sensitive-file warnings.
- [ ] Explicit push and pull; protect unsaved work and avoid destructive operations without permission.

## Stage 7 — Advanced port and process manager

- [ ] Verified project associations, resource usage, uptime and addresses.
- [ ] Search and filters, conflict explanations and available-port suggestions.
- [ ] Stop only reliably owned DevDock processes.

## Stage 8 — Developer diagnostics

- [ ] CPU/RAM history and development tool version detection.
- [ ] Health checks, actionable startup errors, running project and task summaries.
- [ ] Sanitised diagnostic export without credentials or sensitive output.

## Stage 9 — UI and user experience

- [ ] Themes, shortcuts, tooltips, refresh settings and accessibility improvements.
- [ ] Responsive layouts, loading/error states and optional system tray.
- [ ] Local preferences and workspace layouts.

## Stage 10 — Packaging and first release

- [ ] Standalone Windows executable, installer, icon, About page and version information.
- [ ] Clean-environment installation, migration, server cleanup and uninstall verification.
- [ ] Automated checks, architecture documentation, screenshots, changelog and release instructions.
- [ ] Prepare distributables; publish only with explicit approval.
