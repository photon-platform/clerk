# CLERK

A command-line tool for situational awareness, repository curation, and agent customization management across the PHOTON and GEOMETOR ecosystems.

## Overview

CLERK (Command-Line Executor for Rapid Knowledge) provides context-sensitive operations based on the current working directory and repository lineage (`~/PROJECTS/<org>/<repo>`). It also serves as the canonical home of the `clerk-branch` and `clerk-rollup` workflow skills and the `clerk` release-curation subagent.

## Integrated Tools

- **`serve` / `ui` / `service` / `doctor`**: Runs the local ``clerkd`` FastAPI + SSE cockpit (``http://127.0.0.1:7777``), launches standalone GTK3/WebKit2GTK ``photon-app`` windows with GNOME Alt-Tab icons, manages ``systemd --user`` units for all local PHOTON/GEOMETOR web apps, and audits workspace/service health.
- **`svxiv`**: Custom-CSS high-speed SVG & image viewer with Shadow-DOM ``adoptedStyleSheets`` layering and paired archival raster facsimile underlays.
- **`status` / `sweep` / `focus` / `mcp`**: 6-level ``NodeContext`` situational awareness, SQLite-cached workspace fleet census, bidirectional Human-AI Focus bridge, and zero-dependency ``clerk-mcp`` stdio MCP server.
- **Adaptive Web Cockpit (`web/js/` Zero-Build Native ES Modules)**: Workspace Fleet & Attention Radar, Organization Slicing (with prompt-style `Git SA` and vertically aligned 10-LED `INSTRUMENTS (SA)` racks), Situational Awareness Repo Cockpit (compact identity header, `.photon`-inspired `GIT` prompt strip with lit/dim `✓ + ! ? $ ↑ ↓` counters, 22-lamp fixed-slot lit/dim Capability Annunciator panel with direct Website `/site/<org>/<repo>/` and managed Folio Review launchers, single-row `DIRS` strip, `BOOKS`/`AGENT` detail rows, and compact `ACTIONS` domain bar), split-pane Smart Command Hub (`Ctrl+P` / `:` with domain tabs, auto-generated JSON Schema parameter forms, danger guards, and `,` local-leader domain popups `,d`/`,g`/`,c`/`,m`/`,s`), split-pane ``src/`` Source Architecture Explorer, split-pane ``docsrc/`` Codex & Docs Navigator, split-pane ``resources/`` Archival & Codex Explorer, Home (``~``) / Root (``/``) System & Storage Dashboards, 3-column Ranger Miller Files (with Pygments syntax highlighting, inline-SVG file-type icons, Ranger-aligned keymap, `@` repo home, `w*` view/app leader chords, `o*` sorting, `dc` folder sizes, persistent `g*` bookmarks, `Ctrl+K` fuzzy finder, `Ctrl+Shift+F` ripgrep search, and numbered `r` Open With modal), Media Contact Sheet Gallery with in-place `Enter` Single-Image Stage toggle, sticky Audio Mini-Player bar, SSE streaming Action Console with Cancel, interactive split-pane Git Workbench (`wg`), and split-pane Todos Workbench (`wt`).
- **`agents`**: Discovers canonical `skills/*` and `agents/*.md` across PHOTON/GEOMETOR tool repos (`photon-platform/clerk`, `photon-platform/publish`, `geometor/.config`, `photon-platform/studio`) and verifies/synchronizes symlinks into workspace `.agents/` and `~/.gemini/config/` (`clerk agents status`, `clerk agents sync`).
- **`init`**: Scaffolds new Python namespace-package projects.
- **`build`**: Shapes Python modules and packages.
- **`curate`**: Organizes git branch, release, and archive management.
- **`log`**: Creates journal-day documentation log entries (`docsrc/log/`).
- **`track`**: Scans for and reports on project tasks/todos.
- **`gather`**: Gathers and summarizes external research content.
- **`navigator`**: TUI Miller-column browser for organizations and repositories.

## Canonical Agent Customizations (`skills/` & `agents/`)

- `skills/clerk-branch/SKILL.md`: Multi-repo feature/fix branching, boundary verification, Python 3.13 `uv --no-sync` baseline checks, and implementation planning.
- `skills/clerk-rollup/SKILL.md`: Branch verification (`pytest`, `ruff check`, `publish build`), `CHANGELOG.rst` + `__version__` + `docsrc/log/` curation, merge to `main`, tagging, and pushing.
- `agents/clerk.md`: Subagent persona for repository hygiene, quality gates, and release rollups.
