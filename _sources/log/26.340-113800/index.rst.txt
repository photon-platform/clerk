:type: log
:date: 26.340-113800
:author: phi

Clerk v0.6.0 — Smart Hierarchical Command Hub, Schema Forms & Decluttered Cockpits
==================================================================================

Major UX and action-architecture release:

- **Split-Pane Smart Command Hub (``Ctrl+P`` / ``:``)**: Replaced the flat action list and raw JSON box with domain tabs (``★ Smart``, ``Docs``, ``Git``, ``Code``, ``Media``, ``System``, ``All``), health-aware recommendations, recent-action recall, and a live right-pane inspector that auto-generates typed parameter forms from each action's JSON Schema with danger confirmation guards and pinned **Dry Run** / **Run Action** controls.
- **Local-Leader ``,`` Domain Popups**: Added non-colliding ``,d`` / ``,g`` / ``,c`` / ``,m`` / ``,s`` / ``,,`` chords opening pre-scoped domain popups with single-key mnemonic dispatch.
- **Decluttered Cockpits & Top Bar**: Replaced the 5-row flat 24-chip wall on Repo Cockpits with contextual card footers plus a 1-row **Suggested / Domains** Smart Action Bar across Repo, Org, and Workspace dashboards, removed the redundant ``#ctx-badge`` breadcrumb pill, and prevented stale ES module caching via ``Cache-Control: no-store`` and ``F5`` hard reloads.
