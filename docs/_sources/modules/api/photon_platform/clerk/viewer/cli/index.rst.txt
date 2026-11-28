photon_platform.clerk.viewer.cli
================================

.. py:module:: photon_platform.clerk.viewer.cli

.. autoapi-nested-parse::

   Command-line interface for ``svxiv`` (``sxiv``-compatible SVG & image viewer).



Functions
---------

.. autoapisummary::

   photon_platform.clerk.viewer.cli.build_parser
   photon_platform.clerk.viewer.cli.parse_config
   photon_platform.clerk.viewer.cli.emit_marked_paths
   photon_platform.clerk.viewer.cli.main


Module Contents
---------------

.. py:function:: build_parser() -> argparse.ArgumentParser

   Build the ``sxiv``-compatible argument parser for ``svxiv``.


.. py:function:: parse_config(argv: collections.abc.Sequence[str] | None = None) -> tuple[photon_platform.clerk.viewer.models.ViewerConfig, pathlib.Path | None]

   Parse CLI arguments into a :class:`ViewerConfig` and optional socket path.


.. py:function:: emit_marked_paths(marked: collections.abc.Sequence[str], stream: TextIO | None = None) -> None

   Write marked paths one per line to ``stream`` (defaults to ``sys.stdout``).


.. py:function:: main(argv: collections.abc.Sequence[str] | None = None, *, stdin: TextIO | None = None, stdout: TextIO | None = None, stderr: TextIO | None = None) -> int

   Entry point for the ``svxiv`` command-line tool.

   :param argv: Optional argument list (defaults to ``sys.argv[1:]``).
   :param stdin: Input stream override for ``-i`` / ``-``.
   :param stdout: Output stream override for ``-o``.
   :param stderr: Error stream override.

   :returns: Process exit status code (``0`` on success).


