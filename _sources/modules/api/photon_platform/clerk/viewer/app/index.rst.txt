photon_platform.clerk.viewer.app
================================

.. py:module:: photon_platform.clerk.viewer.app

.. autoapi-nested-parse::

   GTK3 + WebKit2GTK 2.50 native viewer host and zero-copy ``svxiv://`` router.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.viewer.app.STATIC_DIR


Exceptions
----------

.. autoapisummary::

   photon_platform.clerk.viewer.app.ViewerDependencyError


Classes
-------

.. autoapisummary::

   photon_platform.clerk.viewer.app.ViewerSession
   photon_platform.clerk.viewer.app.SvxivSchemeHub
   photon_platform.clerk.viewer.app.SvxivWindow


Functions
---------

.. autoapisummary::

   photon_platform.clerk.viewer.app.load_gtk_webkit
   photon_platform.clerk.viewer.app.guess_mime_type
   photon_platform.clerk.viewer.app.get_scheme_hub
   photon_platform.clerk.viewer.app.eval_js
   photon_platform.clerk.viewer.app.run_standalone
   photon_platform.clerk.viewer.app.run_daemon_server


Module Contents
---------------

.. py:data:: STATIC_DIR
   :type:  pathlib.Path

.. py:exception:: ViewerDependencyError

   Bases: :py:obj:`RuntimeError`


   Raised when GTK3 or WebKit2GTK 4.0 bindings are unavailable.


.. py:function:: load_gtk_webkit() -> tuple[Any, Any, Any, Any, Any, Any]

   Import and return ``(Gtk, Gdk, WebKit2, GLib, Gio, Soup)`` lazily.

   :raises ViewerDependencyError: With actionable installation guidance when
       ``PyGObject`` or ``WebKit2-4.0`` typelibs are missing.


.. py:function:: guess_mime_type(path: pathlib.Path) -> str

   Return an accurate HTTP Content-Type for a local media or static file.


.. py:class:: ViewerSession(items: list[photon_platform.clerk.viewer.models.MediaItem], config: photon_platform.clerk.viewer.models.ViewerConfig, *, session_id: str | None = None, render_mode: bool = False)

   Pure-Python state & ``svxiv://`` URI router backing a single viewer window.

   Separating URI resolution from GTK widgets allows thorough headless unit
   testing of ``svxiv://`` endpoints, CSS profiles, and asset resolution.


   .. py:attribute:: session_id
      :value: '0000000000'



   .. py:attribute:: items


   .. py:attribute:: config


   .. py:attribute:: render_mode
      :value: False



   .. py:attribute:: style_engine


   .. py:attribute:: marked_paths
      :type:  list[str]
      :value: []



   .. py:method:: build_list_payload() -> dict[str, Any]

      Build the initial JSON bootstrap payload served at ``svxiv://list/<sid>``.



   .. py:method:: get_item(idx: int) -> photon_platform.clerk.viewer.models.MediaItem | None

      Return the :class:`MediaItem` at zero-based index ``idx``, if valid.



   .. py:method:: resolve_asset_path(item: photon_platform.clerk.viewer.models.MediaItem, relpath: str) -> pathlib.Path | None

      Safely resolve a relative sibling asset path against ``item.path.parent``.



   .. py:method:: handle_uri(uri: str) -> tuple[int, str, bytes]

      Resolve a ``svxiv://`` URI into ``(http_status, content_type, body)``.

      Supported routes (both session-scoped and default-session shorthand):
      - ``svxiv://app/<sid>/<file>`` or ``svxiv://app/<file>``
      - ``svxiv://list/<sid>`` or ``svxiv://list``
      - ``svxiv://svg/<sid>/<idx>``
      - ``svxiv://item/<sid>/<idx>``
      - ``svxiv://asset/<sid>/<idx>/<relpath>``
      - ``svxiv://css/<sid>/<kind>[/<arg>]``



.. py:class:: SvxivSchemeHub

   Process-wide registry multiplexing ``svxiv://`` requests across sessions.


   .. py:method:: register_session(session: ViewerSession) -> None

      Register an active :class:`ViewerSession` for ``svxiv://`` routing.



   .. py:method:: unregister_session(session_id: str) -> None

      Unregister a closed session.



   .. py:method:: ensure_webkit_scheme(context: Any, web_kit2: Any, gio: Any, glib: Any, soup: Any) -> None

      Register the custom ``svxiv://`` scheme once on ``WebKit2.WebContext``.



   .. py:method:: resolve_session_for_uri(uri: str) -> ViewerSession | None

      Select the :class:`ViewerSession` addressed by ``uri``.



.. py:function:: get_scheme_hub() -> SvxivSchemeHub

   Return the process-wide :class:`SvxivSchemeHub` singleton.


.. py:function:: eval_js(webview: Any, script: str) -> None

   Evaluate JavaScript on a WebKit2 WebView using the non-deprecated 2.50 API.


.. py:class:: SvxivWindow(session: ViewerSession, *, on_closed: collections.abc.Callable[[list[str]], None] | None = None)

   Native GTK3 + WebKit2GTK window hosting one :class:`ViewerSession`.


   .. py:attribute:: session


   .. py:attribute:: webview


   .. py:attribute:: window


   .. py:method:: show() -> None

      Present the window and load the viewer shell via ``svxiv://``.



.. py:function:: run_standalone(items: list[photon_platform.clerk.viewer.models.MediaItem], config: photon_platform.clerk.viewer.models.ViewerConfig) -> list[str]

   Launch a standalone GTK3 + WebKit2GTK viewer window and return marked paths.


.. py:function:: run_daemon_server(socket_path: pathlib.Path | None = None) -> None

   Start the warm GTK3 + WebKit2GTK daemon listening on a Unix domain socket.


