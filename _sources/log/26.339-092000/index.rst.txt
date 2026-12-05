:type: log
:date: 26.339-092000
:author: phi

Clerk v0.5.0 — Modular ES Cockpit, Search, Git & Todos Workbenches, Resources Explorer
======================================================================================

Major cockpit architecture and workflow release:

- **Zero-Build Native ES Modules**: Split the monolithic ``web/clerk.js`` into 14 focused ES modules under ``web/js/`` and ``web/js/views/``, verified end-to-end in WebKit2GTK.
- **Global Search, Sorting & Bookmarks**: Added ``Ctrl+K`` fuzzy repo/file finder, ``Ctrl+Shift+F`` ripgrep content search with line jump, Ranger ``o*`` sorting and ``dc`` cumulative directory sizes, and persistent ``g*`` custom bookmarks in ``~/.config/clerk/bookmarks.toml``.
- **Interactive Split-Pane Git & Todos Workbenches**: Upgraded ``wg`` Git view to full stage/unstage/discard/commit/branch/stash/sync with per-file and commit diffs, and ``wt`` Todos view to live split preview with inline creation and ``.archive/`` completion.
- **Dedicated ``resources/`` Explorer, Streaming Console & Sticky Audio Bar**: Added archival folio inspection (Scan PNG ↔ RST ↔ SVG switching), live SSE streaming action console with ``SIGTERM`` cancel, persistent always-stoppable audio mini-player bar, and zero-warning ``ruff`` cleanup across the entire repository.
