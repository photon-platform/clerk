photon_platform.clerk.viewer.daemon
===================================

.. py:module:: photon_platform.clerk.viewer.daemon

.. autoapi-nested-parse::

   Optional warm Unix-domain-socket daemon for near-instant ``svxiv`` launches.



Classes
-------

.. autoapisummary::

   photon_platform.clerk.viewer.daemon.DaemonSocketListener


Functions
---------

.. autoapisummary::

   photon_platform.clerk.viewer.daemon.default_socket_path
   photon_platform.clerk.viewer.daemon.encode_message
   photon_platform.clerk.viewer.daemon.decode_message
   photon_platform.clerk.viewer.daemon.build_open_request
   photon_platform.clerk.viewer.daemon.is_daemon_running
   photon_platform.clerk.viewer.daemon.send_daemon_request


Module Contents
---------------

.. py:function:: default_socket_path() -> pathlib.Path

   Return the per-user warm daemon socket path (``/run/user/$UID/svxiv.sock``).


.. py:function:: encode_message(payload: dict[str, Any]) -> bytes

   Encode a JSON-RPC message as a single UTF-8 newline-delimited frame.


.. py:function:: decode_message(line: bytes | str) -> dict[str, Any]

   Decode a single newline-delimited JSON-RPC frame into a dictionary.

   :param line: Raw bytes or string payload.

   :returns: Parsed JSON object dictionary.

   :raises ValueError: If the payload is empty, invalid JSON, or not a JSON object.


.. py:function:: build_open_request(item_paths: list[str], config: photon_platform.clerk.viewer.models.ViewerConfig, *, cwd: pathlib.Path | None = None) -> dict[str, Any]

   Construct a JSON-RPC ``open`` request payload for the warm daemon.


.. py:function:: is_daemon_running(socket_path: pathlib.Path | None = None, *, timeout: float = 0.5) -> bool

   Return True if a live ``svxiv`` daemon responds to ``ping`` on ``socket_path``.


.. py:function:: send_daemon_request(payload: dict[str, Any], *, socket_path: pathlib.Path | None = None, timeout: float | None = None) -> dict[str, Any]

   Send one JSON-RPC request to the warm daemon and await its JSON response.

   :param payload: Request dictionary (e.g. from :func:`build_open_request`).
   :param socket_path: Unix domain socket path override.
   :param timeout: Optional socket timeout in seconds (``None`` waits until window close).

   :returns: Decoded response dictionary from the daemon.


.. py:class:: DaemonSocketListener(on_open: collections.abc.Callable[[dict[str, Any], collections.abc.Callable[[dict[str, Any]], None]], None], *, on_shutdown: collections.abc.Callable[[], None] | None = None, socket_path: pathlib.Path | None = None)

   Non-blocking AF_UNIX server managing warm ``svxiv`` daemon client requests.

   Designed to plug directly into GLib's main loop via ``GLib.io_add_watch``
   (using :meth:`fileno` and :meth:`accept_once`) or to be driven directly in
   isolated unit tests without GTK.


   .. py:attribute:: socket_path


   .. py:method:: start() -> pathlib.Path

      Bind the Unix domain socket, removing any stale unattached socket file.



   .. py:method:: fileno() -> int

      Return the listening socket file descriptor for ``GLib.io_add_watch``.



   .. py:method:: accept_once() -> bool

      Accept and dispatch one pending client connection.

      :returns: True to keep the IO watch alive, False if listener is closed.



   .. py:method:: close() -> None

      Close the listening socket and remove the socket file from disk.



