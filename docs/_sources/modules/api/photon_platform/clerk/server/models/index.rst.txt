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


