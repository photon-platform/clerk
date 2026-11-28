photon_platform.clerk.doctor
============================

.. py:module:: photon_platform.clerk.doctor

.. autoapi-nested-parse::

   Workspace, toolchain, Press manifest, agent symlink, and managed-service diagnostics.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.doctor.check_press_manifest_alignment
   photon_platform.clerk.doctor.run_doctor
   photon_platform.clerk.doctor.doctor_cmd


Module Contents
---------------

.. py:function:: check_press_manifest_alignment(projects_dir: pathlib.Path) -> dict[str, Any]

   Compare ``geometor/press/resources/shelf.yaml`` against live ``geometor/`` directories.


.. py:function:: run_doctor(config: photon_platform.clerk.config.ClerkConfig | None = None) -> dict[str, Any]

   Run an end-to-end health audit of the PHOTON / GEOMETOR workspace and services.

   :param config: Optional :class:`ClerkConfig` override.

   :returns: Structured JSON-serializable diagnostic report.


.. py:function:: doctor_cmd(as_json: bool) -> None

   Audit Python toolchain, managed web services, agents, Press manifest, and fleet health.


