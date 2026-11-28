photon_platform.clerk.service
=============================

.. py:module:: photon_platform.clerk.service

.. autoapi-nested-parse::

   Declarative ``systemd --user`` and XDG ``.desktop`` service manager for PHOTON web apps.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.service.default_systemd_user_dir
   photon_platform.clerk.service.default_applications_dir
   photon_platform.clerk.service.render_systemd_unit
   photon_platform.clerk.service.render_desktop_entry
   photon_platform.clerk.service.service_status
   photon_platform.clerk.service.install_service
   photon_platform.clerk.service.uninstall_service
   photon_platform.clerk.service.control_service
   photon_platform.clerk.service.service_logs
   photon_platform.clerk.service.probe_service_health
   photon_platform.clerk.service.install_all_services
   photon_platform.clerk.service.launch_service_window
   photon_platform.clerk.service.render_services_toml
   photon_platform.clerk.service.service_cmd


Module Contents
---------------

.. py:function:: default_systemd_user_dir() -> pathlib.Path

   Return ``~/.config/systemd/user`` (honoring ``XDG_CONFIG_HOME``).


.. py:function:: default_applications_dir() -> pathlib.Path

   Return ``~/.local/share/applications`` (honoring ``XDG_DATA_HOME``).


.. py:function:: render_systemd_unit(spec: photon_platform.clerk.config.ServiceSpec) -> str

   Render an unprivileged ``systemd --user`` unit file for ``spec``.

   :param spec: Declarative :class:`ServiceSpec`.

   :returns: Formatted INI unit file text.


.. py:function:: render_desktop_entry(spec: photon_platform.clerk.config.ServiceSpec, *, launcher_bin: str | None = None) -> str

   Render an XDG ``.desktop`` file for Pop!_OS Super launcher and Alt-Tab identity.

   :param spec: Declarative :class:`ServiceSpec`.
   :param launcher_bin: Explicit path to ``photon-app`` (defaults to ``~/.local/bin/photon-app``).

   :returns: Formatted ``.desktop`` file text.


.. py:function:: service_status(service_id: str, *, systemd_dir: pathlib.Path | None = None) -> dict[str, Any]

   Inspect installation and live ``systemd --user`` status for ``service_id``.


.. py:function:: install_service(spec: photon_platform.clerk.config.ServiceSpec, *, systemd_dir: pathlib.Path | None = None, applications_dir: pathlib.Path | None = None, enable: bool = True, start: bool = True, dry_run: bool = False) -> dict[str, Any]

   Write ``.service`` and ``.desktop`` files for ``spec`` and optionally enable/start it.


.. py:function:: uninstall_service(service_id: str, *, systemd_dir: pathlib.Path | None = None, applications_dir: pathlib.Path | None = None, dry_run: bool = False) -> dict[str, Any]

   Disable, stop, and remove the ``.service`` and ``.desktop`` files for ``service_id``.


.. py:function:: control_service(service_id: str, verb: str) -> dict[str, Any]

   Run ``systemctl --user <verb> <service_id>.service``.


.. py:function:: service_logs(service_id: str, *, lines: int = 80) -> dict[str, Any]

   Fetch recent ``journalctl --user`` logs for ``service_id``.


.. py:function:: probe_service_health(spec: photon_platform.clerk.config.ServiceSpec, *, systemd_dir: pathlib.Path | None = None) -> dict[str, Any]

   Combine systemd status, live TCP port reachability, and command interpreter check.


.. py:function:: install_all_services(*, config: photon_platform.clerk.config.ClerkConfig | None = None, systemd_dir: pathlib.Path | None = None, applications_dir: pathlib.Path | None = None, enable: bool = True, start: bool = True, dry_run: bool = False) -> list[dict[str, Any]]

   Install systemd units and ``.desktop`` launchers for every discovered PHOTON service.


.. py:function:: launch_service_window(spec: photon_platform.clerk.config.ServiceSpec, *, new_window: bool = False, detach: bool = True, launcher_bin: str | None = None) -> dict[str, Any]

   Launch or raise ``spec`` inside a standalone GTK3/WebKit2GTK ``photon-app`` window.


.. py:function:: render_services_toml(specs: list[photon_platform.clerk.config.ServiceSpec]) -> str

   Serialize service specifications to a clean documented ``services.toml`` file.


.. py:function:: service_cmd() -> None

   Manage persistent ``systemd --user`` background services and ``.desktop`` launchers.


