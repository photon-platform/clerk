:type: log
:date: 26.333-125800
:author: phi
:tags: uv, python, doctor, clerk

Python & ``uv`` Virtual-Environment Hygiene Diagnostics (v0.3.4)
================================================================

.. summary::

   Added ``check_venv_health`` to ``clerk doctor`` to catch accidental empty
   stub ``.venv`` directories, non-3.13 virtual environments (respecting
   explicit ``.python-version`` pins), legacy ``venv/`` directories, and broken
   ``.venv`` symlinks across all workspace orgs and repositories.

Verification
------------

- Added unit tests for ``check_venv_health`` and ``run_doctor`` venv reporting.
- Verified ``ruff check``, ``pytest``, and clean ``publish build``.
