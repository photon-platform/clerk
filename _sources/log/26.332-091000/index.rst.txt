:type: log
:date: 26.332-091000
:author: phi

Clerk Management Platform v0.3.0
================================

Completed and verified the unified PHOTON Clerk Management Platform across Phases 0–5 plus major UI/UX expansions:

- **Situational Awareness & MCP (`v0.3.0`)**: Implemented 6-level ``NodeContext`` detection, SQLite WAL census caching, declarative Action Registry, ``clerk-mcp`` stdio MCP server (10 tools), and ``clerk doctor``.
- **``svxiv`` & ``photon-app`` Shell**: Built custom-CSS Shadow-DOM SVG viewer and unified GTK3/WebKit2GTK standalone app shell with multi-resolution GNOME Alt-Tab icons, ``systemd --user`` multi-app management, and ``F11``/``f`` fullscreen shortcuts.
- **Ranger-in-the-Browser Cockpit**: Added multi-tab Miller columns (``[``/``]`` sibling navigation, inline-SVG file-type icons, Pygments Obsidian-Amber syntax highlighting with clickable outline jumps), Media Gallery, Git, Todos, Home/Root System & Storage Dashboards, and dedicated split-pane ``src/`` Source Explorer and ``docsrc/`` Codex & Docs Navigator.
- **Verification**: 60/60 ``pytest`` tests passing (including headless WebKit2GTK E2E), clean ``ruff check``, and full Sphinx ``publish build``.
