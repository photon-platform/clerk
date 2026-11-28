photon_platform.clerk.actions.cli
=================================

.. py:module:: photon_platform.clerk.actions.cli

.. autoapi-nested-parse::

   Click CLI commands for action discovery (`clerk actions`) and execution (`clerk do`).



Functions
---------

.. autoapisummary::

   photon_platform.clerk.actions.cli.actions_cmd
   photon_platform.clerk.actions.cli.do_cmd


Module Contents
---------------

.. py:function:: actions_cmd(path: str, show_all: bool, no_interactive: bool, as_json: bool) -> None

   List context-aware actions valid at PATH.


.. py:function:: do_cmd(action_id: str, path: str, params_kv: tuple[str, ...], params_json: str | None, dry_run: bool, as_json: bool) -> None

   Execute a registered Clerk action by ACTION_ID at PATH.


