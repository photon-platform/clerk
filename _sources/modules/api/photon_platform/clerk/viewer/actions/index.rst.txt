photon_platform.clerk.viewer.actions
====================================

.. py:module:: photon_platform.clerk.viewer.actions

.. autoapi-nested-parse::

   Clerk focus pinning and ``sxiv``-compatible external key-handler integration.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.viewer.actions.default_focus_file
   photon_platform.clerk.viewer.actions.write_focus_pins
   photon_platform.clerk.viewer.actions.find_key_handler
   photon_platform.clerk.viewer.actions.run_key_handler


Module Contents
---------------

.. py:function:: default_focus_file() -> pathlib.Path

   Return the canonical Clerk AI focus file path (``~/.local/state/clerk/focus.json``).


.. py:function:: write_focus_pins(paths: collections.abc.Sequence[pathlib.Path | str], *, focus_file: pathlib.Path | None = None, slot: str = 'default') -> pathlib.Path

   Atomically write pinned media item paths to Clerk's ``focus.json``.

   Delegates to :func:`photon_platform.clerk.focus.set_focus` so named focus
   slots are preserved alongside top-level ``svxiv`` compatibility fields.

   :param paths: Ordered media item paths to pin (typically marked items or current item).
   :param focus_file: Optional override destination (defaults to ``~/.local/state/clerk/focus.json``).
   :param slot: Focus slot name (defaults to ``"default"``).

   :returns: Path to the written focus JSON file.


.. py:function:: find_key_handler(config_home: pathlib.Path | None = None) -> pathlib.Path | None

   Locate an executable ``svxiv`` or fallback ``sxiv`` key-handler script.

   Searches ``$XDG_CONFIG_HOME/svxiv/exec/key-handler`` first, then falls back to
   ``$XDG_CONFIG_HOME/sxiv/exec/key-handler``.

   :param config_home: Optional XDG config base directory override.

   :returns: Path to the executable key-handler script, or ``None`` if absent.


.. py:function:: run_key_handler(key: str, paths: collections.abc.Sequence[pathlib.Path | str], *, handler_path: pathlib.Path | None = None, timeout: float = 30.0) -> tuple[int, str, str]

   Invoke an ``sxiv``-compatible key-handler with newline-delimited paths on stdin.

   :param key: Key token pressed after ``Ctrl+x`` (e.g. ``"e"``, ``"c"``, ``"x"``).
   :param paths: Selected/current paths fed to the handler's standard input.
   :param handler_path: Explicit executable path; auto-discovered when omitted.
   :param timeout: Subprocess timeout in seconds.

   :returns: Tuple of ``(returncode, stdout, stderr)``.

   :raises FileNotFoundError: If no executable key-handler is found.


