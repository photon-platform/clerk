photon_platform.clerk.actions.registry
======================================

.. py:module:: photon_platform.clerk.actions.registry

.. autoapi-nested-parse::

   Core ActionSpec, ActionResult, JSON Schema validation, and ActionRegistry.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.actions.registry.ActionSafety
   photon_platform.clerk.actions.registry.ActionScope
   photon_platform.clerk.actions.registry.ActionProminence
   photon_platform.clerk.actions.registry.ACTION_GROUPS


Classes
-------

.. autoapisummary::

   photon_platform.clerk.actions.registry.ActionResult
   photon_platform.clerk.actions.registry.ActionSpec
   photon_platform.clerk.actions.registry.ActionRegistry


Functions
---------

.. autoapisummary::

   photon_platform.clerk.actions.registry.summarize_action_groups
   photon_platform.clerk.actions.registry.recommend_action_ids
   photon_platform.clerk.actions.registry.validate_against_schema
   photon_platform.clerk.actions.registry.get_default_registry


Module Contents
---------------

.. py:data:: ActionSafety

.. py:data:: ActionScope

.. py:data:: ActionProminence

.. py:data:: ACTION_GROUPS
   :type:  tuple[dict[str, str], ...]

.. py:class:: ActionResult

   Structured JSON-serializable output returned by every Clerk action.


   .. py:attribute:: ok
      :type:  bool


   .. py:attribute:: action_id
      :type:  str


   .. py:attribute:: path
      :type:  str


   .. py:attribute:: dry_run
      :type:  bool
      :value: False



   .. py:attribute:: summary
      :type:  str
      :value: ''



   .. py:attribute:: data
      :type:  dict[str, Any]


   .. py:attribute:: error
      :type:  str | None
      :value: None



   .. py:attribute:: elapsed_ms
      :type:  float
      :value: 0.0



   .. py:method:: to_dict() -> dict[str, Any]

      Serialize result to a JSON-compatible dictionary.



.. py:class:: ActionSpec

   Declarative specification for one context-aware Clerk action.


   .. py:attribute:: id
      :type:  str


   .. py:attribute:: title
      :type:  str


   .. py:attribute:: description
      :type:  str


   .. py:attribute:: category
      :type:  str


   .. py:attribute:: levels
      :type:  frozenset[str]


   .. py:attribute:: handler
      :type:  ActionHandler


   .. py:attribute:: key
      :type:  str | None
      :value: None



   .. py:attribute:: requires
      :type:  frozenset[str]


   .. py:attribute:: archetypes
      :type:  frozenset[str] | None
      :value: None



   .. py:attribute:: safety
      :type:  ActionSafety
      :value: 'read'



   .. py:attribute:: group
      :type:  str
      :value: ''



   .. py:attribute:: scope
      :type:  ActionScope
      :value: 'repo'



   .. py:attribute:: danger
      :type:  bool
      :value: False



   .. py:attribute:: prominence
      :type:  ActionProminence
      :value: 'secondary'



   .. py:attribute:: mnemonic
      :type:  str | None
      :value: None



   .. py:attribute:: input_schema
      :type:  dict[str, Any]


   .. py:property:: resolved_group
      :type: str


      Return normalized UI domain group (``docs|git|code|media|system``).


   .. py:method:: applies_to(ctx: photon_platform.clerk.context.Context) -> bool

      Return whether this action is valid for the given :class:`Context`.



   .. py:method:: to_dict() -> dict[str, Any]

      Serialize metadata and JSON Schema (excluding the Python callable).



.. py:function:: summarize_action_groups(specs: list[ActionSpec]) -> list[dict[str, Any]]

   Return ordered domain group metadata with counts for ``specs``.


.. py:function:: recommend_action_ids(ctx: photon_platform.clerk.context.Context, specs: list[ActionSpec], *, repo_info: dict[str, Any] | None = None) -> list[str]

   Rank high-value contextual action IDs for the current node & live repo health.


.. py:function:: validate_against_schema(schema: dict[str, Any], params: dict[str, Any]) -> list[str]

   Validate ``params`` against a subset of JSON Schema (required, types, enums).

   :param schema: JSON Schema object definition (``properties``, ``required``).
   :param params: Caller-supplied parameter dictionary.

   :returns: List of human-readable validation error strings (empty when valid).


.. py:class:: ActionRegistry

   Central registry of context-aware actions shared by CLI, Web UI, and MCP.


   .. py:method:: register(spec: ActionSpec) -> None

      Register or replace an :class:`ActionSpec` by its unique ``id``.



   .. py:method:: get(action_id: str) -> ActionSpec | None

      Look up an action by ``action_id``.



   .. py:method:: list_all() -> list[ActionSpec]

      Return all registered actions sorted by category and id.



   .. py:method:: list_for_context(ctx: photon_platform.clerk.context.Context, *, include_interactive: bool = True) -> list[ActionSpec]

      Return all actions valid at ``ctx`` sorted by category and id.



   .. py:method:: execute(ctx: photon_platform.clerk.context.Context, action_id: str, params: dict[str, Any] | None = None, *, dry_run: bool = False, allow_interactive: bool = True) -> ActionResult

      Validate and execute a registered action against ``ctx``.

      :param ctx: Resolved :class:`Context` for the target path.
      :param action_id: Registered action identifier (e.g. ``"publish.build"``).
      :param params: Optional parameter dictionary matching ``spec.input_schema``.
      :param dry_run: Request dry-run execution when supported by the action.
      :param allow_interactive: Reject ``interactive`` GUI actions when ``False`` (e.g. MCP).

      :returns: Structured :class:`ActionResult`.



.. py:function:: get_default_registry() -> ActionRegistry

   Return the process-wide default :class:`ActionRegistry` populated with built-ins and adapters.


