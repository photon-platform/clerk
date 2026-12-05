photon_platform.clerk.config
============================

.. py:module:: photon_platform.clerk.config

.. autoapi-nested-parse::

   Unified configuration, file openers, jump bookmarks, and service specs for Clerk.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.config.DEFAULT_IGNORE_DIRS
   photon_platform.clerk.config.DEFAULT_OPENERS


Classes
-------

.. autoapisummary::

   photon_platform.clerk.config.OpenerRule
   photon_platform.clerk.config.ServiceSpec
   photon_platform.clerk.config.ClerkConfig


Functions
---------

.. autoapisummary::

   photon_platform.clerk.config.default_config_dir
   photon_platform.clerk.config.default_cache_dir
   photon_platform.clerk.config.default_state_dir
   photon_platform.clerk.config.default_projects_dir
   photon_platform.clerk.config.load_config
   photon_platform.clerk.config.load_openers
   photon_platform.clerk.config.resolve_opener
   photon_platform.clerk.config.load_services
   photon_platform.clerk.config.load_merged_bookmarks
   photon_platform.clerk.config.save_user_bookmark
   photon_platform.clerk.config.delete_user_bookmark


Module Contents
---------------

.. py:data:: DEFAULT_IGNORE_DIRS
   :type:  frozenset[str]

.. py:function:: default_config_dir() -> pathlib.Path

   Return the XDG-compliant Clerk configuration directory.


.. py:function:: default_cache_dir() -> pathlib.Path

   Return the XDG-compliant Clerk cache directory.


.. py:function:: default_state_dir() -> pathlib.Path

   Return the XDG-compliant Clerk state directory.


.. py:function:: default_projects_dir() -> pathlib.Path

   Return the workspace root containing PHOTON/GEOMETOR org folders.


.. py:class:: OpenerRule

   Declarative file-extension opener rule for Clerk.


   .. py:attribute:: name
      :type:  str


   .. py:attribute:: extensions
      :type:  tuple[str, ...]


   .. py:attribute:: command
      :type:  tuple[str, ...]


   .. py:attribute:: terminal
      :type:  bool
      :value: False



   .. py:attribute:: detach
      :type:  bool
      :value: True



   .. py:method:: matches(path: pathlib.Path) -> bool

      Return whether ``path`` matches this opener rule.



   .. py:method:: to_dict() -> dict[str, Any]

      Serialize rule to a JSON-friendly dictionary.



.. py:data:: DEFAULT_OPENERS
   :type:  tuple[OpenerRule, ...]

.. py:class:: ServiceSpec

   Declarative local desktop-web service specification (``systemd --user`` + App Shell).


   .. py:attribute:: id
      :type:  str


   .. py:attribute:: title
      :type:  str


   .. py:attribute:: command
      :type:  tuple[str, ...]


   .. py:attribute:: host
      :type:  str
      :value: '127.0.0.1'



   .. py:attribute:: port
      :type:  int
      :value: 7777



   .. py:attribute:: working_dir
      :type:  pathlib.Path | None
      :value: None



   .. py:attribute:: icon
      :type:  str | None
      :value: None



   .. py:attribute:: app_id
      :type:  str | None
      :value: None



   .. py:attribute:: auto_start
      :type:  bool
      :value: True



   .. py:property:: url
      :type: str


      Return the base localhost URL for this service.


   .. py:method:: to_dict() -> dict[str, Any]

      Serialize service specification to a JSON-friendly dictionary.



.. py:class:: ClerkConfig

   Resolved Clerk configuration across workspace, cache, state, and UI settings.


   .. py:attribute:: projects_dir
      :type:  pathlib.Path


   .. py:attribute:: config_dir
      :type:  pathlib.Path


   .. py:attribute:: cache_dir
      :type:  pathlib.Path


   .. py:attribute:: state_dir
      :type:  pathlib.Path


   .. py:attribute:: editor
      :type:  str
      :value: 'nvim'



   .. py:attribute:: terminal
      :type:  str
      :value: 'gnome-terminal'



   .. py:attribute:: server_host
      :type:  str
      :value: '127.0.0.1'



   .. py:attribute:: server_port
      :type:  int
      :value: 7777



   .. py:attribute:: ignore_dirs
      :type:  frozenset[str]


   .. py:attribute:: bookmarks
      :type:  dict[str, pathlib.Path]


   .. py:attribute:: default_org_view
      :type:  str
      :value: 'action_needed'



   .. py:property:: census_db_path
      :type: pathlib.Path


      Return the SQLite census cache database path.


   .. py:property:: focus_file_path
      :type: pathlib.Path


      Return the shared Human-AI focus state file path.


   .. py:method:: to_dict() -> dict[str, Any]

      Serialize configuration to a JSON-friendly dictionary.



.. py:function:: load_config(config_dir: pathlib.Path | None = None) -> ClerkConfig

   Load Clerk settings from ``~/.config/clerk/config.toml`` with clean defaults.

   :param config_dir: Optional override directory containing ``config.toml``.

   :returns: Populated :class:`ClerkConfig` instance.


.. py:function:: load_openers(config: ClerkConfig | None = None) -> list[OpenerRule]

   Load declarative opener rules from ``openers.toml`` prepended to defaults.

   :param config: Optional :class:`ClerkConfig` providing ``config_dir``.

   :returns: Ordered list of :class:`OpenerRule` entries (first match wins).


.. py:function:: resolve_opener(path: pathlib.Path | str, config: ClerkConfig | None = None) -> OpenerRule

   Resolve the first matching :class:`OpenerRule` for ``path``.

   :param path: Target file path.
   :param config: Optional Clerk configuration.

   :returns: The matching :class:`OpenerRule` (falls back to ``xdg-open``).


.. py:function:: load_services(config: ClerkConfig | None = None) -> list[ServiceSpec]

   Load declarative local web service specs from built-in discovery + ``services.toml``.

   :param config: Optional Clerk configuration.

   :returns: List of configured :class:`ServiceSpec` definitions.


.. py:function:: load_merged_bookmarks(cfg: ClerkConfig) -> dict[str, str]

   Return merged default + ``config.toml`` + ``bookmarks.toml`` map preserving ``cfg.projects_dir``.


.. py:function:: save_user_bookmark(key: str, target_path: pathlib.Path | str, *, config: ClerkConfig | None = None) -> dict[str, Any]

   Persist a single-character custom ``g<key>`` bookmark into ``bookmarks.toml``.


.. py:function:: delete_user_bookmark(key: str, *, config: ClerkConfig | None = None) -> dict[str, Any]

   Remove a custom bookmark from ``bookmarks.toml``.


