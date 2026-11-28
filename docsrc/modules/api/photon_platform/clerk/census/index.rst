photon_platform.clerk.census
============================

.. py:module:: photon_platform.clerk.census

.. autoapi-nested-parse::

   Fast SQLite mtime-cached situational awareness census across all PHOTON/GEOMETOR orgs.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.census.CENSUS_SCHEMA_VERSION


Classes
-------

.. autoapisummary::

   photon_platform.clerk.census.RepoSnapshot
   photon_platform.clerk.census.OrgSummary
   photon_platform.clerk.census.WorkspaceSweepResult
   photon_platform.clerk.census.CensusStore


Functions
---------

.. autoapisummary::

   photon_platform.clerk.census.scan_repo
   photon_platform.clerk.census.discover_orgs
   photon_platform.clerk.census.discover_org_repos
   photon_platform.clerk.census.sweep_workspace
   photon_platform.clerk.census.inspect_node


Module Contents
---------------

.. py:data:: CENSUS_SCHEMA_VERSION
   :value: 1


.. py:class:: RepoSnapshot

   Empirical git, documentation, codex, studio, and process snapshot for one repo.


   .. py:attribute:: org
      :type:  str


   .. py:attribute:: name
      :type:  str


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: archetype
      :type:  str


   .. py:attribute:: capabilities
      :type:  tuple[str, ...]
      :value: ()



   .. py:attribute:: version
      :type:  str
      :value: ''



   .. py:attribute:: description
      :type:  str
      :value: ''



   .. py:attribute:: medallion_path
      :type:  str | None
      :value: None



   .. py:attribute:: has_git
      :type:  bool
      :value: False



   .. py:attribute:: branch
      :type:  str | None
      :value: None



   .. py:attribute:: is_dirty
      :type:  bool
      :value: False



   .. py:attribute:: dirty_count
      :type:  int
      :value: 0



   .. py:attribute:: staged_count
      :type:  int
      :value: 0



   .. py:attribute:: unstaged_count
      :type:  int
      :value: 0



   .. py:attribute:: untracked_count
      :type:  int
      :value: 0



   .. py:attribute:: ahead
      :type:  int
      :value: 0



   .. py:attribute:: behind
      :type:  int
      :value: 0



   .. py:attribute:: stash_count
      :type:  int
      :value: 0



   .. py:attribute:: latest_tag
      :type:  str | None
      :value: None



   .. py:attribute:: last_commit_ts
      :type:  int
      :value: 0



   .. py:attribute:: last_commit_subject
      :type:  str
      :value: ''



   .. py:attribute:: has_docsrc
      :type:  bool
      :value: False



   .. py:attribute:: has_docs
      :type:  bool
      :value: False



   .. py:attribute:: docs_status
      :type:  str
      :value: 'none'



   .. py:attribute:: docsrc_rst_count
      :type:  int
      :value: 0



   .. py:attribute:: py_file_count
      :type:  int
      :value: 0



   .. py:attribute:: test_file_count
      :type:  int
      :value: 0



   .. py:attribute:: todo_count
      :type:  int
      :value: 0



   .. py:attribute:: latest_log_date
      :type:  str | None
      :value: None



   .. py:attribute:: pdf_count
      :type:  int
      :value: 0



   .. py:attribute:: folio_png_count
      :type:  int
      :value: 0



   .. py:attribute:: folio_rst_count
      :type:  int
      :value: 0



   .. py:attribute:: svg_count
      :type:  int
      :value: 0



   .. py:attribute:: has_apparatus
      :type:  bool
      :value: False



   .. py:attribute:: folio_review_stats
      :type:  dict[str, int]


   .. py:attribute:: book_subtrees
      :type:  tuple[dict[str, str], ...]
      :value: ()



   .. py:attribute:: video_package_count
      :type:  int
      :value: 0



   .. py:attribute:: youtube_published_count
      :type:  int
      :value: 0



   .. py:attribute:: press_series
      :type:  str | None
      :value: None



   .. py:attribute:: press_stage
      :type:  str | None
      :value: None



   .. py:attribute:: health_flags
      :type:  tuple[str, ...]
      :value: ()



   .. py:attribute:: governing_skills
      :type:  tuple[str, ...]
      :value: ()



   .. py:attribute:: companion_mcp_servers
      :type:  tuple[str, ...]
      :value: ()



   .. py:property:: needs_attention
      :type: bool


      Return whether this repo has any actionable health flag.


   .. py:method:: to_dict() -> dict[str, Any]

      Serialize snapshot to a JSON-friendly dictionary.



   .. py:method:: from_dict(data: dict[str, Any]) -> RepoSnapshot
      :classmethod:


      Reconstruct a :class:`RepoSnapshot` from cached JSON data.



.. py:class:: OrgSummary

   Aggregated situational-awareness rollup for one organization directory.


   .. py:attribute:: org
      :type:  str


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: repo_count
      :type:  int


   .. py:attribute:: git_repo_count
      :type:  int


   .. py:attribute:: dirty_count
      :type:  int


   .. py:attribute:: non_main_count
      :type:  int


   .. py:attribute:: ahead_count
      :type:  int


   .. py:attribute:: missing_docs_count
      :type:  int


   .. py:attribute:: stale_docs_count
      :type:  int


   .. py:attribute:: todo_count
      :type:  int


   .. py:attribute:: org_todo_count
      :type:  int


   .. py:attribute:: archetype_counts
      :type:  dict[str, int]


   .. py:method:: to_dict() -> dict[str, Any]

      Serialize summary to a JSON-friendly dictionary.



.. py:class:: WorkspaceSweepResult

   Result of sweeping an organization or the entire workspace.


   .. py:attribute:: workspace_root
      :type:  str


   .. py:attribute:: org_filter
      :type:  str | None


   .. py:attribute:: elapsed_ms
      :type:  float


   .. py:attribute:: cache_hits
      :type:  int


   .. py:attribute:: cache_misses
      :type:  int


   .. py:attribute:: total_repos
      :type:  int


   .. py:attribute:: matched_repos
      :type:  int


   .. py:attribute:: dirty_count
      :type:  int


   .. py:attribute:: non_main_count
      :type:  int


   .. py:attribute:: ahead_count
      :type:  int


   .. py:attribute:: missing_docs_count
      :type:  int


   .. py:attribute:: stale_docs_count
      :type:  int


   .. py:attribute:: total_todos
      :type:  int


   .. py:attribute:: archetype_counts
      :type:  dict[str, int]


   .. py:attribute:: orgs
      :type:  tuple[OrgSummary, ...]


   .. py:attribute:: repos
      :type:  tuple[RepoSnapshot, ...]


   .. py:method:: to_dict() -> dict[str, Any]

      Serialize sweep result to a JSON-friendly dictionary.



.. py:function:: scan_repo(repo_dir: pathlib.Path, *, org_name: str | None = None, shelf_entry: dict[str, str] | None = None) -> RepoSnapshot

   Perform a full read-only telemetry scan of a single repository directory.

   :param repo_dir: Repository root directory.
   :param org_name: Parent organization name (defaults to ``repo_dir.parent.name``).
   :param shelf_entry: Optional Press ``shelf.yaml`` enrichment dict.

   :returns: Populated :class:`RepoSnapshot`.


.. py:function:: discover_orgs(workspace_root: pathlib.Path) -> list[pathlib.Path]

   Return sorted organization directories directly under ``workspace_root``.


.. py:function:: discover_org_repos(org_dir: pathlib.Path, *, include_hidden_repos: bool = False) -> list[pathlib.Path]

   Return sorted repository and standalone project directories under ``org_dir``.


.. py:class:: CensusStore(db_path: pathlib.Path)

   SQLite-backed mtime cache for fast multi-org repository census sweeps.


   .. py:attribute:: db_path


   .. py:method:: load_all() -> dict[str, tuple[str, RepoSnapshot]]

      Load all cached ``(fingerprint, RepoSnapshot)`` records keyed by resolved path.



   .. py:method:: upsert_many(records: collections.abc.Iterable[tuple[str, str, RepoSnapshot]]) -> None

      Persist freshly scanned snapshots into SQLite.



.. py:function:: sweep_workspace(*, workspace_root: pathlib.Path | None = None, org: str | None = None, dirty: bool = False, non_main: bool = False, ahead: bool = False, missing_docs: bool = False, stale_docs: bool = False, has_todos: bool = False, needs_attention: bool = False, archetype: str | None = None, capability: str | None = None, query: str | None = None, sort_by: str = 'name', refresh: bool = False, config: photon_platform.clerk.config.ClerkConfig | None = None, max_workers: int = 8) -> WorkspaceSweepResult

   Sweep one org or the full workspace using the SQLite mtime cache.

   :param workspace_root: Root directory containing org folders (defaults to ``~/PROJECTS``).
   :param org: Optional single organization name to scope the sweep.
   :param dirty: Include only dirty repositories.
   :param non_main: Include only repos checked out on a non-``main``/``master`` branch.
   :param ahead: Include only repos with unpushed commits ahead of upstream.
   :param missing_docs: Include only repos with ``docsrc/`` lacking built ``docs/index.html``.
   :param stale_docs: Include only repos whose ``docsrc/`` is newer than ``docs/index.html``.
   :param has_todos: Include only repos with open todo files.
   :param needs_attention: Include only repos with any active health flag.
   :param archetype: Filter by primary archetype (e.g. ``"codex"``, ``"code"``).
   :param capability: Filter by capability flag (e.g. ``"studio_video"``, ``"mcp_server"``).
   :param query: Case-insensitive substring query on org/name/archetype/description.
   :param sort_by: Sort order (``"name"``, ``"recent"``, ``"dirty"``, ``"health"``, ``"archetype"``).
   :param refresh: Ignore cached entries and rescan every repository.
   :param config: Optional :class:`ClerkConfig`.
   :param max_workers: Thread pool concurrency for cache misses.

   :returns: Structured :class:`WorkspaceSweepResult`.


.. py:function:: inspect_node(path: pathlib.Path | str, *, include_children: bool = False, include_interactive: bool = True, refresh: bool = False, config: photon_platform.clerk.config.ClerkConfig | None = None) -> dict[str, Any]

   Produce a unified situational-awareness report for any node level.

   Works seamlessly at ``workspace``, ``org``, ``repo``, ``subtree``, ``file``,
   and arbitrary ``filesystem`` paths.

   :param path: Target path to inspect.
   :param include_children: Include child directory/repo summaries when true.
   :param refresh: Force fresh repository scanning bypassing SQLite cache.
   :param config: Optional :class:`ClerkConfig`.

   :returns: JSON-serializable situational-awareness dictionary.


