:type: log
:date: 26.340-085500
:author: phi

Clerk v0.5.1 — Direct Repo Home Hotkey (@)
==========================================

Quick navigation release:

- **Direct Repo Home Shortcut (``@``)**: Pressing ``@`` from any mode (Files, Gallery, Git, Todos, or nested ``src/``/``docsrc/``/``resources/`` explorers) now resolves the active repository root (``project_root``) and jumps straight to the Repo Cockpit home (``dashboard`` mode) while preserving tab navigation history (``H``).
- **Documentation & E2E Coverage**: Documented ``@`` in the status-bar hint and ``?`` Help modal, and added headless WebKit2GTK E2E test coverage in ``tests/test_web_ui.py``.
