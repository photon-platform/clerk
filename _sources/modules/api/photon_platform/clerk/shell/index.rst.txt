photon_platform.clerk.shell
===========================

.. py:module:: photon_platform.clerk.shell

.. autoapi-nested-parse::

   Reusable GTK3 + WebKit2GTK 2.50 single-instance & multi-window Desktop App Shell.

   Provides ``photon-app`` and ``clerk ui``:

   - Dedicated Alt-Tab icon, ``WM_CLASS``, and Pop!_OS global-hotkey raise/focus
     via ``Gtk.Application(application_id=...)``.
   - ``--new`` (or ``Ctrl+Shift+N`` inside the window) spawns an independent
     side-by-side native window inside the same process.
   - Works with ``clerkd`` (FastAPI) AND any existing Flask app (``phi-WORKS``,
     ``dots-and-prayers``, ``publish folio``, ``geometor/explorer``).



Functions
---------

.. autoapisummary::

   photon_platform.clerk.shell.is_port_open
   photon_platform.clerk.shell.ensure_local_service_ready
   photon_platform.clerk.shell.build_clerk_url
   photon_platform.clerk.shell.ensure_desktop_launcher
   photon_platform.clerk.shell.launch_app_shell
   photon_platform.clerk.shell.parse_shell_args
   photon_platform.clerk.shell.main


Module Contents
---------------

.. py:function:: is_port_open(host: str, port: int, timeout: float = 0.2) -> bool

   Return whether a localhost TCP port is accepting connections.


.. py:function:: ensure_local_service_ready(url: str, *, service_id: str | None = None, wait_seconds: float = 5.0) -> bool

   Ensure the localhost backend for ``url`` is reachable, starting it if needed.

   1. Returns immediately if the TCP port is already open.
   2. If ``service_id`` is given, tries ``systemctl --user start <service_id>.service``.
   3. For ``clerkd`` when systemd hasn't been installed yet, falls back to an
      embedded background Uvicorn thread so ``clerk ui`` works zero-config.


.. py:function:: build_clerk_url(base_url: str, *, path: pathlib.Path | str | None = None, slot: str | None = None) -> str

   Compose a Clerk Web UI URL with optional initial path or focus slot hash.


.. py:function:: ensure_desktop_launcher(*, app_id: str, title: str, url: str, wm_class: str, icon_path: str | None = None, service_id: str | None = None, applications_dir: pathlib.Path | None = None) -> pathlib.Path | None

   Ensure ``<app_id>.desktop`` exists so GNOME / Pop!_OS Alt-Tab resolves the app icon.

   GNOME Shell matches GTK windows by ``_GTK_APPLICATION_ID`` (``<app_id>.desktop``)
   and ``StartupWMClass``. Auto-provisioning this lightweight XDG entry guarantees a
   real Alt-Tab & Dock icon even before ``clerk service install`` is run.


.. py:function:: launch_app_shell(*, url: str, app_id: str = 'org.photon.Clerk', title: str = 'PHOTON Clerk', icon_path: str | None = None, wm_class: str | None = None, width: int = 1480, height: int = 920, new_window: bool = False, service_id: str | None = None) -> int

   Launch (or raise/focus) a native GTK3 + WebKit2GTK 2.50 chromeless app window.

   :param url: Localhost URL to render.
   :param app_id: Reverse-DNS GTK application ID for single-instance focus raising.
   :param title: Native window title.
   :param icon_path: Optional SVG/PNG icon file path for Alt-Tab and launcher.
   :param wm_class: Optional X11 ``WM_CLASS`` string.
   :param width: Initial window width in pixels.
   :param height: Initial window height in pixels.
   :param new_window: Force opening a new independent window even if one exists.
   :param service_id: Optional ``systemd --user`` service ID to auto-start if offline.

   :returns: GTK application exit status code.


.. py:function:: parse_shell_args(argv: collections.abc.Sequence[str] | None = None) -> argparse.Namespace

   Parse ``photon-app`` CLI arguments.


.. py:function:: main(argv: collections.abc.Sequence[str] | None = None) -> None

   Entry point for ``photon-app``.


