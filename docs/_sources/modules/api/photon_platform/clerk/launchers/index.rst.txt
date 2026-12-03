photon_platform.clerk.launchers
===============================

.. py:module:: photon_platform.clerk.launchers

.. autoapi-nested-parse::

   Built-in static website serving helpers and managed Folio Review session lifecycle.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.launchers.make_gtk_app_id
   photon_platform.clerk.launchers.resolve_site_root
   photon_platform.clerk.launchers.build_site_url
   photon_platform.clerk.launchers.find_repo_icon
   photon_platform.clerk.launchers.open_url_in_browser
   photon_platform.clerk.launchers.list_folio_sessions
   photon_platform.clerk.launchers.get_folio_session
   photon_platform.clerk.launchers.launch_site_viewer
   photon_platform.clerk.launchers.ensure_folio_server
   photon_platform.clerk.launchers.launch_folio_viewer
   photon_platform.clerk.launchers.stop_folio_session
   photon_platform.clerk.launchers.list_open_options
   photon_platform.clerk.launchers.execute_open_option


Module Contents
---------------

.. py:function:: make_gtk_app_id(prefix: str, *parts: str) -> str

   Build a valid GLib/GTK reverse-DNS ``application_id`` from arbitrary repo segments.


.. py:function:: resolve_site_root(repo_root: pathlib.Path | str) -> pathlib.Path | None

   Return the servable HTML root for ``repo_root`` (``docs/`` first, then repo root).


.. py:function:: build_site_url(repo_root: pathlib.Path | str, *, projects_dir: pathlib.Path, base_url: str = '', subpath: str = '') -> str | None

   Return the ``/site/<org>/<repo>/...`` URL if ``repo_root`` has a built site under ``projects_dir``.


.. py:function:: find_repo_icon(repo_root: pathlib.Path | str, *, prefer_folio: bool = False) -> pathlib.Path | None

   Locate the best PNG icon for a repository's standalone ``photon-app`` window.


.. py:function:: open_url_in_browser(url: str, *, dry_run: bool = False) -> list[str] | None

   Open ``url`` in the user's preferred desktop web browser (detached).


.. py:function:: list_folio_sessions(config: photon_platform.clerk.config.ClerkConfig | None = None) -> list[dict[str, Any]]

   Return all currently live managed Folio Review server sessions.


.. py:function:: get_folio_session(repo_root: pathlib.Path | str, config: photon_platform.clerk.config.ClerkConfig | None = None) -> dict[str, Any] | None

   Return the live Folio Review session for ``repo_root``, if any.


.. py:function:: launch_site_viewer(repo_root: pathlib.Path | str, *, target: str = 'app', subpath: str = '', new_window: bool = False, config: photon_platform.clerk.config.ClerkConfig | None = None, dry_run: bool = False) -> dict[str, Any]

   Open a repository's built website served via ``clerkd`` ``/site/<org>/<repo>/``.


.. py:function:: ensure_folio_server(repo_root: pathlib.Path | str, *, preferred_port: int | None = None, config: photon_platform.clerk.config.ClerkConfig | None = None, dry_run: bool = False, wait_seconds: float = 8.0) -> dict[str, Any]

   Ensure a single tracked ``folio_review`` server is running for ``repo_root``.


.. py:function:: launch_folio_viewer(repo_root: pathlib.Path | str, *, target: str = 'app', port: int | None = None, new_window: bool = False, config: photon_platform.clerk.config.ClerkConfig | None = None, dry_run: bool = False) -> dict[str, Any]

   Ensure Folio Review server is running for ``repo_root`` and open it in app/browser/url.


.. py:function:: stop_folio_session(repo_root_or_port: pathlib.Path | str | int, config: photon_platform.clerk.config.ClerkConfig | None = None) -> dict[str, Any]

   Terminate a tracked Folio Review server by repo path or port number.


.. py:function:: list_open_options(path: pathlib.Path | str, *, config: photon_platform.clerk.config.ClerkConfig | None = None) -> list[dict[str, Any]]

   Build Ranger-style ranked ``Open With`` options for a file or directory.


.. py:function:: execute_open_option(path: pathlib.Path | str, *, option_id: str | None = None, custom_cmd: str | None = None, paths: list[str] | None = None, config: photon_platform.clerk.config.ClerkConfig | None = None, dry_run: bool = False) -> dict[str, Any]

   Execute a chosen ``Open With`` option or custom command on ``path``.


