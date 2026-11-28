photon_platform.clerk.server.highlight
======================================

.. py:module:: photon_platform.clerk.server.highlight

.. autoapi-nested-parse::

   Server-side syntax highlighting for Clerk's file viewer via Pygments.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.server.highlight.resolve_lexer
   photon_platform.clerk.server.highlight.highlight_source


Module Contents
---------------

.. py:function:: resolve_lexer(filename: str, text: str = '') -> pygments.lexer.Lexer

   Pick the best Pygments lexer for ``filename`` and optional file content.


.. py:function:: highlight_source(text: str, filename: str) -> tuple[str, str, int]

   Render ``text`` into line-numbered, syntax-highlighted HTML rows.

   Every token is HTML-escaped and split cleanly across newline boundaries so
   multi-line strings and comments keep balanced ``<span>`` tags on every row.

   :param text: Source text to highlight.
   :param filename: Filename (or path) used for lexer detection.

   :returns: Tuple of ``(html_rows, lexer_display_name, line_count)``.


