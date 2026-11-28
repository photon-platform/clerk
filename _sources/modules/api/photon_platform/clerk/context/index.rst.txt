photon_platform.clerk.context
=============================

.. py:module:: photon_platform.clerk.context

.. autoapi-nested-parse::

   Six-level context detection, archetype classification, and AI process routing.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.context.NodeLevel
   photon_platform.clerk.context.ARCHETYPES
   photon_platform.clerk.context.NodeContext


Classes
-------

.. autoapisummary::

   photon_platform.clerk.context.Context


Functions
---------

.. autoapisummary::

   photon_platform.clerk.context.classify_file_kind
   photon_platform.clerk.context.detect_archetype_and_capabilities
   photon_platform.clerk.context.route_processes
   photon_platform.clerk.context.determine_context


Module Contents
---------------

.. py:data:: NodeLevel

.. py:data:: ARCHETYPES
   :type:  tuple[str, ...]
   :value: ('codex', 'catalog', 'code', 'portal', 'studio', 'music', 'cad', 'seer', 'webapp', 'infra',...


.. py:function:: classify_file_kind(path: pathlib.Path) -> str

   Classify an individual file into a semantic Clerk file kind.

   :param path: File path to inspect.

   :returns: Semantic file kind identifier (e.g. ``"python"``, ``"folio_svg"``).


.. py:function:: detect_archetype_and_capabilities(project_root: pathlib.Path, *, org_name: str | None = None) -> tuple[str, frozenset[str]]

   Infer the primary repository archetype and composable capability flags.

   :param project_root: Repository or standalone project root directory.
   :param org_name: Optional organization directory name.

   :returns: Tuple of ``(primary_archetype, capabilities)``.


.. py:function:: route_processes(*, archetype: str, capabilities: frozenset[str], subtree: str | None = None, org_name: str | None = None, repo_name: str | None = None) -> tuple[tuple[str, ...], tuple[str, ...]]

   Map node archetype, capabilities, and subtree to governing skills and MCP servers.

   :param archetype: Primary repository archetype.
   :param capabilities: Composable capability flag set.
   :param subtree: Optional active subtree (e.g. ``"videos"``, ``"docsrc"``).
   :param org_name: Optional organization name.
   :param repo_name: Optional repository name.

   :returns: Tuple of ``(governing_skills, companion_mcp_servers)``.


.. py:class:: Context

   Resolved 6-level filesystem, archetype, git, and AI process context.


   .. py:attribute:: path
      :type:  pathlib.Path


   .. py:attribute:: org_name
      :type:  str | None
      :value: None



   .. py:attribute:: repo_name
      :type:  str | None
      :value: None



   .. py:attribute:: project_root
      :type:  pathlib.Path | None
      :value: None



   .. py:attribute:: git_branch
      :type:  str | None
      :value: None



   .. py:attribute:: is_dirty
      :type:  bool
      :value: False



   .. py:attribute:: level
      :type:  NodeLevel
      :value: 'filesystem'



   .. py:attribute:: workspace_root
      :type:  pathlib.Path | None
      :value: None



   .. py:attribute:: org_root
      :type:  pathlib.Path | None
      :value: None



   .. py:attribute:: subtree
      :type:  str | None
      :value: None



   .. py:attribute:: file_kind
      :type:  str | None
      :value: None



   .. py:attribute:: archetype
      :type:  str
      :value: 'generic'



   .. py:attribute:: capabilities
      :type:  frozenset[str]


   .. py:attribute:: governing_skills
      :type:  tuple[str, ...]
      :value: ()



   .. py:attribute:: companion_mcp_servers
      :type:  tuple[str, ...]
      :value: ('clerk',)



   .. py:attribute:: health_flags
      :type:  tuple[str, ...]
      :value: ()



   .. py:property:: is_project
      :type: bool


      Return whether ``path`` sits inside a detected repository/project root.


   .. py:property:: is_src
      :type: bool


      Return whether ``path`` is inside a ``src`` subtree.


   .. py:property:: is_docs
      :type: bool


      Return whether ``path`` is inside ``docs`` or ``docsrc``.


   .. py:property:: is_tests
      :type: bool


      Return whether ``path`` is inside a ``tests`` subtree.


   .. py:method:: to_dict() -> dict[str, Any]

      Serialize the context to a JSON-compatible dictionary.



   .. py:method:: export_for_agent() -> str

      Export the current context as a structured text summary for agents.

      :returns: Newline-delimited key/value summary of the detected context.



.. py:data:: NodeContext

.. py:function:: determine_context(path: pathlib.Path | str) -> Context

   Determine the 6-level workspace/repository/process context for ``path``.

   Handles arbitrary OS paths, the ``PROJECTS`` workspace root, organization
   directories (even when an org-level ``pyproject.toml`` workspace manifest is
   present), git and non-git project roots, semantic subtrees, and files.

   :param path: Directory or file path to inspect.

   :returns: Populated :class:`Context` instance.


