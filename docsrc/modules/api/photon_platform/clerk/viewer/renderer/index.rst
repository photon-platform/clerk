photon_platform.clerk.viewer.renderer
=====================================

.. py:module:: photon_platform.clerk.viewer.renderer

.. autoapi-nested-parse::

   Headless offscreen PNG renderer backed by WebKit2GTK ``get_snapshot()``.



Exceptions
----------

.. autoapisummary::

   photon_platform.clerk.viewer.renderer.ViewerDependencyError
   photon_platform.clerk.viewer.renderer.ViewerDisplayError


Functions
---------

.. autoapisummary::

   photon_platform.clerk.viewer.renderer.compute_render_size
   photon_platform.clerk.viewer.renderer.render_item_to_png
   photon_platform.clerk.viewer.renderer.render_path_to_png
   photon_platform.clerk.viewer.renderer.has_display_env


Module Contents
---------------

.. py:exception:: ViewerDependencyError

   Bases: :py:obj:`RuntimeError`


   Raised when GTK3 or WebKit2GTK 4.0 bindings are unavailable.


.. py:exception:: ViewerDisplayError

   Bases: :py:obj:`RuntimeError`


   Raised when no X11/Wayland display is available for offscreen rendering.


.. py:function:: compute_render_size(item: photon_platform.clerk.viewer.models.MediaItem, *, width: int = 1200, height: int = 0) -> tuple[int, int]

   Compute target pixel ``(width, height)`` honoring an SVG's ``viewBox`` ratio.

   :param item: Target media item to render.
   :param width: Requested output pixel width (default ``1200``).
   :param height: Requested output pixel height, or ``0`` to derive from aspect ratio.

   :returns: Clamped ``(width, height)`` integer pixel dimensions.


.. py:function:: render_item_to_png(item: photon_platform.clerk.viewer.models.MediaItem, output_path: pathlib.Path, config: photon_platform.clerk.viewer.models.ViewerConfig, *, timeout_ms: int = 15000) -> pathlib.Path

   Render an SVG or raster item offscreen with full CSS cascade to a PNG file.

   Uses ``Gtk.OffscreenWindow`` + ``WebKit2.WebView.get_snapshot()`` through the
   exact same ``svxiv://`` URI scheme and Shadow DOM stylesheet cascade used by
   the interactive viewer.

   :param item: Media item to render.
   :param output_path: Destination ``.png`` path (parent directories created automatically).
   :param config: Viewer configuration controlling theme, profile, and ``--css`` overrides.
   :param timeout_ms: Maximum wait time in milliseconds before aborting.

   :returns: Resolved path to the written PNG file.

   :raises ViewerDependencyError: If GTK3/WebKit2GTK bindings are unavailable.
   :raises ViewerDisplayError: If no display server is reachable (run under ``xvfb-run -a``).
   :raises RuntimeError: If rendering times out or snapshot acquisition fails.


.. py:function:: render_path_to_png(source_path: pathlib.Path | str, output_path: pathlib.Path | str, *, width: int = 1200, height: int = 0, theme: str = 'dark', profile: str = 'auto', css_files: list[pathlib.Path] | None = None) -> pathlib.Path

   Convenience API to render a single file path to PNG headlessly.


.. py:function:: has_display_env() -> bool

   Return True if an X11 or Wayland display environment variable is present.


