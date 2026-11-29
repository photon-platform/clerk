photon_platform.clerk.doctor
============================

.. py:module:: photon_platform.clerk.doctor

.. autoapi-nested-parse::

   Workspace, toolchain, Press manifest, agent symlink, and managed-service diagnostics.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.doctor.CONTEXT_MAX_BYTES
   photon_platform.clerk.doctor.EXPECTED_PYTHON_MINOR


Functions
---------

.. autoapisummary::

   photon_platform.clerk.doctor.check_press_manifest_alignment
   photon_platform.clerk.doctor.check_context_health
   photon_platform.clerk.doctor.check_venv_health
   photon_platform.clerk.doctor.run_doctor
   photon_platform.clerk.doctor.doctor_cmd


Module Contents
---------------

.. py:data:: CONTEXT_MAX_BYTES
   :value: 20000


.. py:data:: EXPECTED_PYTHON_MINOR
   :value: '3.13'


.. py:function:: check_press_manifest_alignment(projects_dir: pathlib.Path) -> dict[str, Any]

   Compare ``geometor/press/resources/shelf.yaml`` against live ``geometor/`` directories.


.. py:function:: check_context_health(projects_dir: pathlib.Path, *, max_bytes: int = CONTEXT_MAX_BYTES) -> dict[str, Any]

   Audit workspace ``GEMINI.md`` hierarchy, symlinks, and root hygiene.

   :param projects_dir: Workspace root (e.g. ``~/PROJECTS``).
   :param max_bytes: Soft byte ceiling for ``GEMINI.md`` files (Antigravity truncates at 24 KB).

   :returns: Structured dictionary describing context-file health and any hygiene findings.


.. py:function:: check_venv_health(projects_dir: pathlib.Path, *, expected_python: str = EXPECTED_PYTHON_MINOR) -> dict[str, Any]

   Audit Python/uv virtual environments across workspace orgs and repositories.

   Flags empty stub ``.venv`` directories (zero installed distributions),
   virtual environments targeting an unexpected Python minor version (unless
   explicitly pinned via ``.python-version``), legacy ``venv/`` directories,
   and broken ``.venv`` symlinks.

   :param projects_dir: Workspace root (e.g. ``~/PROJECTS``).
   :param expected_python: Expected default Python ``major.minor`` version.

   :returns: Structured dictionary summarizing virtual-environment health.


.. py:function:: run_doctor(config: photon_platform.clerk.config.ClerkConfig | None = None) -> dict[str, Any]

   Run an end-to-end health audit of the PHOTON / GEOMETOR workspace and services.

   :param config: Optional :class:`ClerkConfig` override.

   :returns: Structured JSON-serializable diagnostic report.


.. py:function:: doctor_cmd(as_json: bool) -> None

   Audit Python toolchain, managed web services, agents, Press manifest, and fleet health.


