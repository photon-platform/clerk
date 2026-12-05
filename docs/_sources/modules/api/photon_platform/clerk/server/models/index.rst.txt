photon_platform.clerk.server.models
===================================

.. py:module:: photon_platform.clerk.server.models

.. autoapi-nested-parse::

   Typed Pydantic request models powering FastAPI validation and ``/docs`` OpenAPI schema.



Classes
-------

.. autoapisummary::

   photon_platform.clerk.server.models.RunActionRequest
   photon_platform.clerk.server.models.FocusSetRequest
   photon_platform.clerk.server.models.ClipboardSetRequest
   photon_platform.clerk.server.models.FsRenameRequest
   photon_platform.clerk.server.models.FsTransferRequest
   photon_platform.clerk.server.models.FsCreateRequest
   photon_platform.clerk.server.models.FsTrashRequest
   photon_platform.clerk.server.models.OpenExternalRequest
   photon_platform.clerk.server.models.SiteLaunchRequest
   photon_platform.clerk.server.models.FolioLaunchRequest
   photon_platform.clerk.server.models.FolioStopRequest
   photon_platform.clerk.server.models.BookmarkSetRequest
   photon_platform.clerk.server.models.GitPathsRequest
   photon_platform.clerk.server.models.GitDiscardRequest
   photon_platform.clerk.server.models.GitCommitRequest
   photon_platform.clerk.server.models.GitCheckoutRequest
   photon_platform.clerk.server.models.GitStashRequest
   photon_platform.clerk.server.models.GitSyncRequest
   photon_platform.clerk.server.models.TodoCreateRequest
   photon_platform.clerk.server.models.TodoArchiveRequest


Module Contents
---------------

.. py:class:: RunActionRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Execute a registered Clerk action at ``path``.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: action_id
      :type:  str


   .. py:attribute:: params
      :type:  dict[str, Any]


   .. py:attribute:: dry_run
      :type:  bool


.. py:class:: FocusSetRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Pin a directory/file and optional selection into a named Human-AI focus slot.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: selected_paths
      :type:  list[str]


   .. py:attribute:: note
      :type:  str | None


   .. py:attribute:: slot
      :type:  str


   .. py:attribute:: source
      :type:  str


.. py:class:: ClipboardSetRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Store yanked (copy) or cut (move) paths shared across tabs and windows.


   .. py:attribute:: mode
      :type:  Literal['copy', 'cut', 'clear']


   .. py:attribute:: paths
      :type:  list[str]


.. py:class:: FsRenameRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Rename a file or directory within its parent.


   .. py:attribute:: src
      :type:  str


   .. py:attribute:: new_name
      :type:  str


   .. py:attribute:: overwrite
      :type:  bool
      :value: False



   .. py:attribute:: dry_run
      :type:  bool
      :value: False



.. py:class:: FsTransferRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Copy or move one or more paths into ``dest_dir``.


   .. py:attribute:: sources
      :type:  list[str]


   .. py:attribute:: dest_dir
      :type:  str


   .. py:attribute:: overwrite
      :type:  bool
      :value: False



   .. py:attribute:: dry_run
      :type:  bool
      :value: False



.. py:class:: FsCreateRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Create a directory or file under ``parent``.


   .. py:attribute:: parent
      :type:  str


   .. py:attribute:: name
      :type:  str


   .. py:attribute:: content
      :type:  str
      :value: ''



   .. py:attribute:: overwrite
      :type:  bool
      :value: False



   .. py:attribute:: dry_run
      :type:  bool
      :value: False



.. py:class:: FsTrashRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Send paths safely to desktop trash via ``gio trash``.


   .. py:attribute:: paths
      :type:  list[str]


   .. py:attribute:: dry_run
      :type:  bool
      :value: False



.. py:class:: OpenExternalRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Launch an external desktop tool, numbered ``Open With`` option, or custom command.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: mode
      :type:  Literal['default', 'editor', 'terminal', 'svxiv', 'mpv']
      :value: 'default'



   .. py:attribute:: paths
      :type:  list[str]


   .. py:attribute:: option_id
      :type:  str | None


   .. py:attribute:: custom_cmd
      :type:  str | None


   .. py:attribute:: dry_run
      :type:  bool


.. py:class:: SiteLaunchRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Open a repository's built website via ``clerkd`` ``/site/<org>/<repo>/``.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: target
      :type:  Literal['app', 'browser', 'url']


   .. py:attribute:: subpath
      :type:  str


   .. py:attribute:: new_window
      :type:  bool


.. py:class:: FolioLaunchRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Start (or reuse) and open a Folio Review server for a codex repository.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: target
      :type:  Literal['app', 'browser', 'server', 'url']


   .. py:attribute:: port
      :type:  int | None


   .. py:attribute:: new_window
      :type:  bool


.. py:class:: FolioStopRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Stop a running managed Folio Review server by repo path or TCP port.


   .. py:attribute:: path
      :type:  str | None


   .. py:attribute:: port
      :type:  int | None


.. py:class:: BookmarkSetRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Save a persistent single-character ``g<key>`` bookmark.


   .. py:attribute:: key
      :type:  str


   .. py:attribute:: path
      :type:  str


.. py:class:: GitPathsRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Stage or unstage one or more repository-relative paths (or all changes).


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: paths
      :type:  list[str]


   .. py:attribute:: all_files
      :type:  bool


.. py:class:: GitDiscardRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Discard working-tree edits on a tracked file.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: rel_path
      :type:  str


   .. py:attribute:: dry_run
      :type:  bool
      :value: False



.. py:class:: GitCommitRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Commit currently staged changes with a message.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: message
      :type:  str


   .. py:attribute:: dry_run
      :type:  bool
      :value: False



.. py:class:: GitCheckoutRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Switch to or create a git branch.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: branch
      :type:  str


   .. py:attribute:: create
      :type:  bool
      :value: False



.. py:class:: GitStashRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Push or pop a git stash entry.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: action
      :type:  Literal['push', 'pop']
      :value: 'push'



   .. py:attribute:: message
      :type:  str
      :value: ''



.. py:class:: GitSyncRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Run git fetch, pull (--ff-only), or push.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: action
      :type:  Literal['fetch', 'pull', 'push']
      :value: 'pull'



.. py:class:: TodoCreateRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Create a new ordered todo file in a repo or scope.


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: title
      :type:  str


   .. py:attribute:: order
      :type:  int


   .. py:attribute:: body
      :type:  str
      :value: ''



   .. py:attribute:: ext
      :type:  Literal['rst', 'md']
      :value: 'rst'



.. py:class:: TodoArchiveRequest

   Bases: :py:obj:`pydantic.BaseModel`


   Archive a completed todo file into ``.archive/``.


   .. py:attribute:: file_path
      :type:  str


