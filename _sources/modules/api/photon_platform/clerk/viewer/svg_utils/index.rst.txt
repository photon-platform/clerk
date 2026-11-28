photon_platform.clerk.viewer.svg_utils
======================================

.. py:module:: photon_platform.clerk.viewer.svg_utils

.. autoapi-nested-parse::

   SVG profile detection, Shadow DOM markup preparation, and asset URI rewriting.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.viewer.svg_utils.read_svg_text
   photon_platform.clerk.viewer.svg_utils.detect_svg_profile
   photon_platform.clerk.viewer.svg_utils.is_relative_asset_href
   photon_platform.clerk.viewer.svg_utils.extract_paired_image_href
   photon_platform.clerk.viewer.svg_utils.rewrite_svg_asset_hrefs
   photon_platform.clerk.viewer.svg_utils.scope_inline_svg_styles
   photon_platform.clerk.viewer.svg_utils.prepare_svg_markup
   photon_platform.clerk.viewer.svg_utils.extract_viewbox
   photon_platform.clerk.viewer.svg_utils.extract_svg_metadata


Module Contents
---------------

.. py:function:: read_svg_text(path: pathlib.Path) -> str

   Read an ``.svg`` or gzip-compressed ``.svgz`` file as UTF-8 text.

   :param path: Path to the SVG file.

   :returns: Decoded SVG source string.


.. py:function:: detect_svg_profile(svg_text: str, path: pathlib.Path | None = None) -> str

   Auto-detect the matching GEOMETOR/PHOTON CSS profile for an SVG.

   Precedence:

   1. ``medallion``: root class includes ``medallion-coin`` or inline ``--med-bg``.
   2. ``publish``: root class includes ``euclid-graphic``, ``data-graphic-id`` attribute,
      or ``geom-line`` / ``geom-circle`` / ``geom-point`` semantic classes.
   3. ``explorer``: root ``id="drawing"`` or explorer structural layers
      (``id="elements"``/``id="graphics"``/``id="points"`` with ``non-scaling-stroke``
      or explorer classes).
   4. ``raw``: standalone SVG requiring no injected ecosystem stylesheet.

   :param svg_text: Raw SVG XML markup.
   :param path: Optional file path for secondary naming hints.

   :returns: One of ``"medallion"``, ``"publish"``, ``"explorer"``, or ``"raw"``.


.. py:function:: is_relative_asset_href(href: str) -> bool

   Return True if an ``href`` points to a local relative asset.


.. py:function:: extract_paired_image_href(svg_text: str) -> str | None

   Extract the relative asset href of a paired facsimile ``<image>`` if present.

   Prefers ``<image class="... facsimile-img ...">`` when multiple image tags exist.

   :param svg_text: Raw SVG markup.

   :returns: Relative image href string, or ``None``.


.. py:function:: rewrite_svg_asset_hrefs(svg_text: str, item_index: int, *, session_id: str = '0') -> str

   Rewrite relative ``<image>`` / ``<feImage>`` hrefs to ``svxiv://asset/...``.

   Ensures sibling facsimile PNGs (e.g. ``href="0003.g1.png"``) load cleanly inside
   Shadow DOM regardless of the custom ``svxiv://app/...`` document origin.

   :param svg_text: Raw SVG markup.
   :param item_index: Zero-based index of the SVG in the active viewer list.
   :param session_id: Active viewer window session identifier.

   :returns: SVG markup with relative image hrefs rewritten to ``svxiv://asset/`` URIs.


.. py:function:: scope_inline_svg_styles(svg_text: str) -> str

   Adapt inline ``<style>`` blocks for Shadow DOM compatibility.

   Rewrites ``:root`` to ``:host, .svxiv-root`` and ``body.light-mode`` /
   ``body.dark-mode`` to ``.svxiv-root.light-mode`` / ``.svxiv-root.dark-mode``
   inside ``<style>`` tags only, leaving geometry and text content untouched.

   :param svg_text: SVG markup string.

   :returns: SVG markup with Shadow-DOM-safe inline style selectors.


.. py:function:: prepare_svg_markup(svg_text: str, item_index: int, *, session_id: str = '0') -> str

   Prepare raw SVG text for safe Shadow DOM injection.

   Strips XML/DOCTYPE prolog declarations, rewrites relative ``<image>`` hrefs to
   ``svxiv://asset/`` URIs, and scopes inline ``<style>`` ``:root`` / ``body.light-mode``
   selectors.

   :param svg_text: Raw SVG XML text from disk.
   :param item_index: Zero-based index of the SVG item.
   :param session_id: Active session identifier for ``svxiv://`` routing.

   :returns: Clean Shadow-DOM-ready SVG markup string.


.. py:function:: extract_viewbox(svg_text: str) -> tuple[float, float, float, float] | None

   Parse the root ``viewBox`` attribute into ``(min_x, min_y, width, height)``.

   :param svg_text: Raw SVG markup.

   :returns: Four-float tuple or ``None`` if absent/invalid.


.. py:function:: extract_svg_metadata(svg_text: str, path: pathlib.Path | None = None) -> dict[str, Any]

   Extract structural metadata from an SVG for HUD, split-view, and rendering.

   :param svg_text: Raw SVG markup.
   :param path: Optional file path.

   :returns: Dictionary with ``profile``, ``viewBox``, ``width``, ``height``,
             ``pairedHref``, ``hasFacsimile``, and ``layers``.


