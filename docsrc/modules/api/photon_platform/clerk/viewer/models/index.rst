photon_platform.clerk.viewer.models
===================================

.. py:module:: photon_platform.clerk.viewer.models

.. autoapi-nested-parse::

   Core data models and constants for the ``svxiv`` SVG & image viewer.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.viewer.models.THEMES
   photon_platform.clerk.viewer.models.PROFILES
   photon_platform.clerk.viewer.models.SVG_EXTENSIONS
   photon_platform.clerk.viewer.models.RASTER_EXTENSIONS
   photon_platform.clerk.viewer.models.SUPPORTED_EXTENSIONS
   photon_platform.clerk.viewer.models.DEFAULT_HEAVY_SVG_KB
   photon_platform.clerk.viewer.models.MediaKind


Classes
-------

.. autoapisummary::

   photon_platform.clerk.viewer.models.MediaItem
   photon_platform.clerk.viewer.models.ViewerConfig


Module Contents
---------------

.. py:data:: THEMES
   :type:  tuple[str, ...]
   :value: ('dark', 'light', 'parchment', 'print', 'checker')


.. py:data:: PROFILES
   :type:  tuple[str, ...]
   :value: ('auto', 'publish', 'explorer', 'medallion', 'raw')


.. py:data:: SVG_EXTENSIONS
   :type:  frozenset[str]

.. py:data:: RASTER_EXTENSIONS
   :type:  frozenset[str]

.. py:data:: SUPPORTED_EXTENSIONS
   :type:  frozenset[str]

.. py:data:: DEFAULT_HEAVY_SVG_KB
   :type:  int
   :value: 350


.. py:data:: MediaKind

.. py:class:: MediaItem

   Represents a single discovered SVG or raster image file with sibling metadata.


   .. py:attribute:: index
      :type:  int


   .. py:attribute:: path
      :type:  pathlib.Path


   .. py:attribute:: kind
      :type:  MediaKind


   .. py:attribute:: size_bytes
      :type:  int
      :value: 0



   .. py:attribute:: paired_raster
      :type:  pathlib.Path | None
      :value: None



   .. py:attribute:: repo_css
      :type:  pathlib.Path | None
      :value: None



   .. py:attribute:: display_rel
      :type:  str
      :value: ''



   .. py:method:: to_dict(*, repo_css_id: str | None = None) -> dict[str, Any]

      Serialize item metadata into a compact payload for the WebKit UI.



.. py:class:: ViewerConfig

   Configuration options controlling ``svxiv`` CLI, GUI, daemon, and render modes.


   .. py:attribute:: paths
      :type:  list[str]
      :value: []



   .. py:attribute:: thumbnail_mode
      :type:  bool
      :value: False



   .. py:attribute:: output_marked
      :type:  bool
      :value: False



   .. py:attribute:: hide_bar
      :type:  bool
      :value: False



   .. py:attribute:: fullscreen
      :type:  bool
      :value: False



   .. py:attribute:: start_index
      :type:  int
      :value: 1



   .. py:attribute:: recursive
      :type:  bool
      :value: False



   .. py:attribute:: from_stdin
      :type:  bool
      :value: False



   .. py:attribute:: css_files
      :type:  list[pathlib.Path]
      :value: []



   .. py:attribute:: theme
      :type:  str
      :value: 'dark'



   .. py:attribute:: profile
      :type:  str
      :value: 'auto'



   .. py:attribute:: daemon
      :type:  bool
      :value: False



   .. py:attribute:: no_daemon
      :type:  bool
      :value: False



   .. py:attribute:: render_output
      :type:  pathlib.Path | None
      :value: None



   .. py:attribute:: render_width
      :type:  int
      :value: 1200



   .. py:attribute:: render_height
      :type:  int
      :value: 0



   .. py:attribute:: heavy_svg_kb
      :type:  int
      :value: 350



   .. py:attribute:: title
      :type:  str | None
      :value: None



   .. py:method:: normalized_theme() -> str

      Return a validated theme identifier, falling back to ``dark``.



   .. py:method:: normalized_profile() -> str

      Return a validated CSS profile identifier, falling back to ``auto``.



   .. py:method:: to_dict() -> dict[str, Any]

      Serialize configuration for JSON-RPC transmission to the warm daemon.



   .. py:method:: from_dict(data: dict[str, Any]) -> ViewerConfig
      :classmethod:


      Reconstruct a :class:`ViewerConfig` from a JSON-RPC dictionary.



