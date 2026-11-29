:type: log
:date: 26.333-094500
:author: phi
:tags: doctor, context, hygiene, clerk

Context-Health Diagnostics in clerk doctor (v0.3.2)
===================================================

.. summary::

   Added ``check_context_health`` to ``clerk doctor`` to audit workspace
   ``GEMINI.md`` hierarchy coverage, flag files approaching Antigravity's 24 KB
   truncation limit (``>20,000`` bytes), detect broken org/root symlinks, and
   catch stray runtime artifacts at ``~/PROJECTS``.

Verification
------------

- **57 passed, 4 skipped** in ``pytest``.
- Zero ``ruff check`` issues on ``doctor.py`` and ``test_service.py``.
- Clean ``publish build`` verified.
