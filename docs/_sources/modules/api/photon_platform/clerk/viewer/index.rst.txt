photon_platform.clerk.viewer
============================

.. py:module:: photon_platform.clerk.viewer

.. autoapi-nested-parse::

   Custom-CSS high-speed SVG & image viewer (``svxiv``) for PHOTON Clerk.

   Core modules remain importable without GTK3/WebKit2GTK (``PyGObject``), while
   launching the interactive GUI or headless renderer checks for ``gi`` lazily
   with actionable install instructions.



Submodules
----------

.. toctree::
   :maxdepth: 1

   /modules/api/photon_platform/clerk/viewer/actions/index
   /modules/api/photon_platform/clerk/viewer/app/index
   /modules/api/photon_platform/clerk/viewer/cli/index
   /modules/api/photon_platform/clerk/viewer/daemon/index
   /modules/api/photon_platform/clerk/viewer/files/index
   /modules/api/photon_platform/clerk/viewer/models/index
   /modules/api/photon_platform/clerk/viewer/renderer/index
   /modules/api/photon_platform/clerk/viewer/styles/index
   /modules/api/photon_platform/clerk/viewer/svg_utils/index


Attributes
----------

.. autoapisummary::

   photon_platform.clerk.viewer.SKIP_DIRS
   photon_platform.clerk.viewer.DEFAULT_HEAVY_SVG_KB
   photon_platform.clerk.viewer.PROFILES
   photon_platform.clerk.viewer.RASTER_EXTENSIONS
   photon_platform.clerk.viewer.SUPPORTED_EXTENSIONS
   photon_platform.clerk.viewer.SVG_EXTENSIONS
   photon_platform.clerk.viewer.THEMES


Classes
-------

.. autoapisummary::

   photon_platform.clerk.viewer.MediaItem
   photon_platform.clerk.viewer.ViewerConfig
   photon_platform.clerk.viewer.StyleEngine


Functions
---------

.. autoapisummary::

   photon_platform.clerk.viewer.default_focus_file
   photon_platform.clerk.viewer.find_key_handler
   photon_platform.clerk.viewer.run_key_handler
   photon_platform.clerk.viewer.write_focus_pins
   photon_platform.clerk.viewer.discover_items
   photon_platform.clerk.viewer.find_paired_raster
   photon_platform.clerk.viewer.find_repo_css
   photon_platform.clerk.viewer.get_theme_css
   photon_platform.clerk.viewer.detect_svg_profile
   photon_platform.clerk.viewer.extract_svg_metadata
   photon_platform.clerk.viewer.prepare_svg_markup
   photon_platform.clerk.viewer.rewrite_svg_asset_hrefs


Package Contents
----------------

.. py:function:: default_focus_file() -> pathlib.Path

   Return the canonical Clerk AI focus file path (``~/.local/state/clerk/focus.json``).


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


.. py:function:: write_focus_pins(paths: collections.abc.Sequence[pathlib.Path | str], *, focus_file: pathlib.Path | None = None, slot: str = 'default') -> pathlib.Path

   Atomically write pinned media item paths to Clerk's ``focus.json``.

   Delegates to :func:`photon_platform.clerk.focus.set_focus` so named focus
   slots are preserved alongside top-level ``svxiv`` compatibility fields.

   :param paths: Ordered media item paths to pin (typically marked items or current item).
   :param focus_file: Optional override destination (defaults to ``~/.local/state/clerk/focus.json``).
   :param slot: Focus slot name (defaults to ``"default"``).

   :returns: Path to the written focus JSON file.


.. py:data:: SKIP_DIRS
   :type:  frozenset[str]

.. py:function:: discover_items(paths: collections.abc.Sequence[str] = (), *, recursive: bool = False, from_stdin: bool = False, stdin_stream: TextIO | None = None, base_dir: pathlib.Path | None = None) -> list[photon_platform.clerk.viewer.models.MediaItem]

   Discover and index supported SVG and raster media files.

   Preserves explicit file ordering from ``argv`` and ``stdin``, naturally
   sorts directory scans, skips VCS/build directories during recursive
   traversal, and deduplicates resolved paths.

   :param paths: Positional CLI file/directory arguments (``"-"`` triggers stdin).
   :param recursive: Whether to descend recursively into directories.
   :param from_stdin: Read additional newline-delimited paths from ``stdin_stream``.
   :param stdin_stream: Stream to read when ``from_stdin`` or ``"-"`` is active.
   :param base_dir: Base working directory for relative display names.

   :returns: Indexed list of :class:`MediaItem` entries.


.. py:function:: find_paired_raster(svg_path: pathlib.Path) -> pathlib.Path | None

   Locate a sibling raster image matching an SVG's stem (e.g. facsimile PNG).

   Checks the SVG's own directory first, then falls back to the mirrored
   ``resources/`` directory for PHOTON/GEOMETOR Book Codex ``docsrc/`` layouts.

   :param svg_path: Path to an ``.svg`` or ``.svgz`` file.

   :returns: Matching sibling raster :class:`Path`, or ``None`` if none exists.


.. py:function:: find_repo_css(item_path: pathlib.Path, *, cache: dict[pathlib.Path, pathlib.Path | None] | None = None) -> pathlib.Path | None

   Walk upward from ``item_path`` to discover repo-local ``custom.css``.

   Looks for ``docsrc/_static/css/custom.css`` or ``_static/css/custom.css``
   up to the nearest repository boundary (``.git``) or filesystem root.

   :param item_path: File or directory path inside a repository.
   :param cache: Optional directory-to-CSS cache to avoid repeated stat calls.

   :returns: Path to discovered ``custom.css``, or ``None``.


.. py:data:: DEFAULT_HEAVY_SVG_KB
   :type:  int
   :value: 350


.. py:data:: PROFILES
   :type:  tuple[str, ...]
   :value: ('auto', 'publish', 'explorer', 'medallion', 'raw')


.. py:data:: RASTER_EXTENSIONS
   :type:  frozenset[str]

.. py:data:: SUPPORTED_EXTENSIONS
   :type:  frozenset[str]

.. py:data:: SVG_EXTENSIONS
   :type:  frozenset[str]

.. py:data:: THEMES
   :type:  tuple[str, ...]
   :value: ('dark', 'light', 'parchment', 'print', 'checker')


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



.. py:class:: StyleEngine(user_css_files: collections.abc.Sequence[pathlib.Path] = ())

   Resolves, caches, and watches ecosystem, repo, and user CSS stylesheets.


   .. py:attribute:: user_css_files
      :type:  list[pathlib.Path]


   .. py:method:: register_repo_css(path: pathlib.Path | None) -> str | None

      Register a discovered repo-local ``custom.css`` and return its ID.



   .. py:method:: get_profile_css(profile: str) -> str

      Return cached CSS text for a profile (``publish``, ``explorer``, ``medallion``, ``raw``).



   .. py:method:: get_user_css() -> str

      Read and concatenate all configured ``--css`` user stylesheets.



   .. py:method:: get_repo_css(css_id: str) -> str

      Read a registered repo-local ``custom.css`` by its short ID.



   .. py:method:: clear_profile_cache() -> None

      Invalidate cached ecosystem profile CSS so reload picks up disk edits.



   .. py:method:: check_updates() -> dict[str, str]

      Poll watched user and repo CSS files for modifications on disk.

      :returns: Mapping of changed channel keys (``"user"`` or ``"repo:<id>"``) to
                freshly loaded CSS strings. Empty dict when nothing changed.



.. py:function:: get_theme_css(theme: str) -> str

   Return CSS custom property declarations for the given viewer theme.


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


.. py:function:: extract_svg_metadata(svg_text: str, path: pathlib.Path | None = None) -> dict[str, Any]

   Extract structural metadata from an SVG for HUD, split-view, and rendering.

   :param svg_text: Raw SVG markup.
   :param path: Optional file path.

   :returns: Dictionary with ``profile``, ``viewBox``, ``width``, ``height``,
             ``pairedHref``, ``hasFacsimile``, and ``layers``.


.. py:function:: prepare_svg_markup(svg_text: str, item_index: int, *, session_id: str = '0') -> str

   Prepare raw SVG text for safe Shadow DOM injection.

   Strips XML/DOCTYPE prolog declarations, rewrites relative ``<image>`` hrefs to
   ``svxiv://asset/`` URIs, and scopes inline ``<style>`` ``:root`` / ``body.light-mode``
   selectors.

   :param svg_text: Raw SVG XML text from disk.
   :param item_index: Zero-based index of the SVG item.
   :param session_id: Active session identifier for ``svxiv://`` routing.

   :returns: Clean Shadow-DOM-ready SVG markup string.


.. py:function:: rewrite_svg_asset_hrefs(svg_text: str, item_index: int, *, session_id: str = '0') -> str

   Rewrite relative ``<image>`` / ``<feImage>`` hrefs to ``svxiv://asset/...``.

   Ensures sibling facsimile PNGs (e.g. ``href="0003.g1.png"``) load cleanly inside
   Shadow DOM regardless of the custom ``svxiv://app/...`` document origin.

   :param svg_text: Raw SVG markup.
   :param item_index: Zero-based index of the SVG in the active viewer list.
   :param session_id: Active viewer window session identifier.

   :returns: SVG markup with relative image hrefs rewritten to ``svxiv://asset/`` URIs.


