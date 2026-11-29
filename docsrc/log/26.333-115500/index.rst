:type: log
:date: 26.333-115500
:author: phi
:tags: lint, docs, hygiene, clerk

Lint Cleanup, Sphinx Warning Fixes & Todo Triage (v0.3.3)
=========================================================

.. summary::

   Applied 85 safe ``ruff`` fixes across ``src/`` and ``tests/``, eliminated
   Sphinx errors and warnings across ``docsrc/usage/``, ``docsrc/demos/``, and
   ``track/core.py``, wired the root ``:hidden:`` toctree, and retired
   completed todos (``mcp_interfaces``, ``expand_engelbart``, ``uv_integration``).

Verification
------------

- **57 passed, 4 skipped** in ``pytest``.
- Clean ``publish build --clean`` verified.
