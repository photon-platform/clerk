photon_platform.clerk.viewer.files
==================================

.. py:module:: photon_platform.clerk.viewer.files

.. autoapi-nested-parse::

   High-speed media file discovery, stdin parsing, and repo CSS detection.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.viewer.files.SKIP_DIRS


Functions
---------

.. autoapisummary::

   photon_platform.clerk.viewer.files.classify_extension
   photon_platform.clerk.viewer.files.find_paired_raster
   photon_platform.clerk.viewer.files.find_repo_css
   photon_platform.clerk.viewer.files.parse_stdin_paths
   photon_platform.clerk.viewer.files.discover_items
   photon_platform.clerk.viewer.files.build_items_from_paths


Module Contents
---------------

.. py:data:: SKIP_DIRS
   :type:  frozenset[str]

.. py:function:: classify_extension(path: pathlib.Path) -> photon_platform.clerk.viewer.models.MediaKind | None

   Classify a file path by supported media extension.

   :param path: Filesystem path to inspect.

   :returns: ``"svg"``, ``"raster"``, or ``None`` if unsupported.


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


.. py:function:: parse_stdin_paths(stream: TextIO) -> list[str]

   Parse newline-delimited (or NUL-delimited) file paths from a stream.

   :param stream: Readable text stream (typically ``sys.stdin``).

   :returns: Ordered list of stripped non-empty path strings.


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


.. py:function:: build_items_from_paths(resolved_paths: collections.abc.Iterable[str | pathlib.Path], *, base_dir: pathlib.Path | None = None) -> list[photon_platform.clerk.viewer.models.MediaItem]

   Construct indexed :class:`MediaItem` objects from pre-resolved paths.

   Useful for the warm daemon receiving an already-expanded item list.

   :param resolved_paths: Iterable of file paths.
   :param base_dir: Base directory for relative display strings.

   :returns: Indexed list of :class:`MediaItem` objects.


