photon_platform.clerk.system
============================

.. py:module:: photon_platform.clerk.system

.. autoapi-nested-parse::

   Read-only system, disk, updates, and home-environment situational awareness.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.system.get_host_vitals
   photon_platform.clerk.system.get_disk_mounts
   photon_platform.clerk.system.get_updates_status
   photon_platform.clerk.system.build_system_dashboard
   photon_platform.clerk.system.scan_directory_sizes


Module Contents
---------------

.. py:function:: get_host_vitals() -> dict[str, Any]

   Return fast, read-only Linux host identity, CPU load, uptime, and memory metrics.


.. py:function:: get_disk_mounts() -> list[dict[str, Any]]

   Return real mounted filesystems with capacity metrics (excluding bind/virtual mounts).


.. py:function:: get_updates_status(*, refresh: bool = False) -> dict[str, Any]

   Check local APT cache upgradable packages, cache freshness, and uv toolchain.

   Strictly read-only and offline (reads local APT cache; never requires sudo or
   network access).


.. py:function:: build_system_dashboard(path: pathlib.Path | str, *, config: photon_platform.clerk.config.ClerkConfig | None = None, refresh: bool = False) -> dict[str, Any]

   Assemble fast situational awareness for Root (``/``), Home (``~``), or any folder.


.. py:function:: scan_directory_sizes(path: pathlib.Path | str, *, max_items: int = 30, include_hidden: bool = True, refresh: bool = False, timeout_s: float = 12.0) -> dict[str, Any]

   Compute top-level child disk usage for ``path`` using ``du`` with TTL caching.

   Uses ``--one-file-system`` so scanning ``/`` never stalls on virtual or remote
   filesystems, and enriches direct child mountpoints (such as a separate ``/home``
   partition) with their real ``statvfs`` used bytes.


