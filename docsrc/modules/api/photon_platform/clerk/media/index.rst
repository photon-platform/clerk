photon_platform.clerk.media
===========================

.. py:module:: photon_platform.clerk.media

.. autoapi-nested-parse::

   Fast recursive media aggregation (SVGs, images, videos, audio, docs) and visual runners.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.media.MediaKind
   photon_platform.clerk.media.MEDIA_KINDS
   photon_platform.clerk.media.MEDIA_PRESETS


Classes
-------

.. autoapisummary::

   photon_platform.clerk.media.MediaEntry
   photon_platform.clerk.media.MediaQueryResult


Functions
---------

.. autoapisummary::

   photon_platform.clerk.media.query_media
   photon_platform.clerk.media.open_in_svxiv
   photon_platform.clerk.media.open_in_mpv


Module Contents
---------------

.. py:data:: MediaKind

.. py:data:: MEDIA_KINDS
   :type:  tuple[str, ...]
   :value: ('images', 'svgs', 'rasters', 'videos', 'audio', 'docs', 'all')


.. py:data:: MEDIA_PRESETS
   :type:  tuple[str, ...]
   :value: ('all', 'folios', 'plates', 'vectors', 'social', 'medallions')


.. py:class:: MediaEntry

   One media asset discovered by :func:`query_media`.


   .. py:attribute:: path
      :type:  pathlib.Path


   .. py:attribute:: rel_path
      :type:  str


   .. py:attribute:: media_type
      :type:  str


   .. py:attribute:: size_bytes
      :type:  int


   .. py:attribute:: mtime
      :type:  float


   .. py:attribute:: exif
      :type:  dict[str, Any] | None
      :value: None



   .. py:method:: to_dict() -> dict[str, Any]

      Serialize media entry to a JSON-friendly dictionary.



.. py:class:: MediaQueryResult

   Structured inventory returned by :func:`query_media`.


   .. py:attribute:: root
      :type:  pathlib.Path


   .. py:attribute:: kind
      :type:  str


   .. py:attribute:: preset
      :type:  str | None


   .. py:attribute:: pattern
      :type:  str | None


   .. py:attribute:: recursive
      :type:  bool


   .. py:attribute:: total_matched
      :type:  int


   .. py:attribute:: truncated
      :type:  bool


   .. py:attribute:: items
      :type:  tuple[MediaEntry, ...]


   .. py:attribute:: counts_by_type
      :type:  dict[str, int]


   .. py:method:: to_dict() -> dict[str, Any]

      Serialize query result to a JSON-friendly dictionary.



.. py:function:: query_media(root: pathlib.Path | str, *, kind: str = 'images', preset: str | None = None, pattern: str | None = None, recursive: bool = True, include_hidden: bool = False, include_exif: bool = False, ignore_dirs: frozenset[str] = DEFAULT_IGNORE_DIRS, limit: int | None = None) -> MediaQueryResult

   Recursively index media and SVG files under ``root``.

   :param root: Directory or single file path to scan.
   :param kind: Media category (``images``, ``svgs``, ``rasters``, ``videos``,
                ``audio``, ``docs``, ``all``).
   :param preset: Optional domain preset (``all``, ``folios``, ``plates``,
                  ``vectors``, ``social``, ``medallions``).
   :param pattern: Optional substring or glob filter on relative path/filename.
   :param recursive: Descend recursively into subdirectories when true.
   :param include_hidden: Include dot-prefixed directories/files when true.
   :param include_exif: Enrich returned items with ``exiftool`` metadata when available.
   :param ignore_dirs: Directory names pruned during recursive scans.
   :param limit: Optional maximum number of items returned in ``items``.

   :returns: Structured :class:`MediaQueryResult`.


.. py:function:: open_in_svxiv(paths: collections.abc.Sequence[pathlib.Path | str], *, thumbnail: bool = True, output_marked: bool = False, extra_args: collections.abc.Sequence[str] = ()) -> list[pathlib.Path]

   Open media paths in ``svxiv`` via stdin, optionally returning marked paths.

   :param paths: Ordered list of SVG/image paths.
   :param thumbnail: Start ``svxiv`` in virtualized thumbnail grid mode (``-t``).
   :param output_marked: Request marked paths on stdout (``-o``) and return them.
   :param extra_args: Additional CLI flags forwarded to ``svxiv``.

   :returns: List of marked :class:`Path` items when ``output_marked`` is true,
             otherwise an empty list.


.. py:function:: open_in_mpv(paths: collections.abc.Sequence[pathlib.Path | str], *, extra_args: collections.abc.Sequence[str] = ()) -> int

   Open video or audio paths as a playlist in ``mpv``.

   :param paths: Ordered list of video/audio file paths.
   :param extra_args: Additional flags forwarded to ``mpv``.

   :returns: ``mpv`` process exit code.


