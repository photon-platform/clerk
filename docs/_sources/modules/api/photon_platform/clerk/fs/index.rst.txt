photon_platform.clerk.fs
========================

.. py:module:: photon_platform.clerk.fs

.. autoapi-nested-parse::

   Safe, structured filesystem operations for Clerk (Ranger-parity file ops).



Classes
-------

.. autoapisummary::

   photon_platform.clerk.fs.FsResult
   photon_platform.clerk.fs.FlatEntry


Functions
---------

.. autoapisummary::

   photon_platform.clerk.fs.rename_path
   photon_platform.clerk.fs.copy_paths
   photon_platform.clerk.fs.move_paths
   photon_platform.clerk.fs.create_dir
   photon_platform.clerk.fs.create_file
   photon_platform.clerk.fs.trash_paths
   photon_platform.clerk.fs.flatten_tree


Module Contents
---------------

.. py:class:: FsResult

   Structured result for any Clerk filesystem operation.


   .. py:attribute:: ok
      :type:  bool


   .. py:attribute:: action
      :type:  str


   .. py:attribute:: dry_run
      :type:  bool
      :value: False



   .. py:attribute:: affected
      :type:  tuple[dict[str, str], ...]
      :value: ()



   .. py:attribute:: errors
      :type:  tuple[str, ...]
      :value: ()



   .. py:method:: to_dict() -> dict[str, Any]

      Serialize result to a JSON-friendly dictionary.



.. py:class:: FlatEntry

   One file discovered by :func:`flatten_tree`.


   .. py:attribute:: path
      :type:  pathlib.Path


   .. py:attribute:: rel_path
      :type:  str


   .. py:attribute:: is_dir
      :type:  bool


   .. py:attribute:: size_bytes
      :type:  int


   .. py:attribute:: mtime
      :type:  float


   .. py:method:: to_dict() -> dict[str, Any]

      Serialize flattened entry to a JSON-friendly dictionary.



.. py:function:: rename_path(src: pathlib.Path | str, new_name: str, *, overwrite: bool = False, dry_run: bool = False) -> FsResult

   Rename a file or directory within its parent directory.

   :param src: Source path to rename.
   :param new_name: New basename (must not contain path separators).
   :param overwrite: Allow replacing an existing destination.
   :param dry_run: Plan the rename without mutating the filesystem.

   :returns: Structured :class:`FsResult`.


.. py:function:: copy_paths(sources: collections.abc.Sequence[pathlib.Path | str], dest_dir: pathlib.Path | str, *, overwrite: bool = False, dry_run: bool = False) -> FsResult

   Copy one or more files/directories into ``dest_dir``.

   :param sources: Paths to copy.
   :param dest_dir: Target destination directory.
   :param overwrite: Allow overwriting existing entries in ``dest_dir``.
   :param dry_run: Plan without copying.

   :returns: Structured :class:`FsResult`.


.. py:function:: move_paths(sources: collections.abc.Sequence[pathlib.Path | str], dest_dir: pathlib.Path | str, *, overwrite: bool = False, dry_run: bool = False) -> FsResult

   Move one or more files/directories into ``dest_dir``.

   :param sources: Paths to move.
   :param dest_dir: Target destination directory.
   :param overwrite: Allow replacing existing destinations.
   :param dry_run: Plan without moving.

   :returns: Structured :class:`FsResult`.


.. py:function:: create_dir(parent: pathlib.Path | str, name: str, *, dry_run: bool = False) -> FsResult

   Create a directory (or nested relative path) under ``parent``.


.. py:function:: create_file(parent: pathlib.Path | str, name: str, *, content: str = '', overwrite: bool = False, dry_run: bool = False) -> FsResult

   Create a new file under ``parent``.


.. py:function:: trash_paths(sources: collections.abc.Sequence[pathlib.Path | str], *, dry_run: bool = False, trash_cmd: collections.abc.Sequence[str] | None = None) -> FsResult

   Safely send paths to the desktop trash via ``gio trash`` (never ``rm -rf``).

   :param sources: Paths to trash.
   :param dry_run: Preview which paths would be trashed without modifying disk.
   :param trash_cmd: Optional command override (defaults to ``("gio", "trash")``).

   :returns: Structured :class:`FsResult`.


.. py:function:: flatten_tree(root: pathlib.Path | str, *, include_hidden: bool = False, max_depth: int | None = None, ignore_dirs: frozenset[str] = DEFAULT_IGNORE_DIRS, limit: int | None = None) -> list[FlatEntry]

   Recursively flatten files under ``root`` (Ranger ``z_`` / ``flat -1`` parity).

   :param root: Directory to flatten.
   :param include_hidden: Include dot-prefixed entries when true.
   :param max_depth: Optional maximum directory depth (``1`` = immediate children).
   :param ignore_dirs: Directory names pruned during traversal.
   :param limit: Optional cap on returned entries.

   :returns: Naturally sorted list of :class:`FlatEntry` objects.


