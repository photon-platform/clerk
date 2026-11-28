photon_platform.clerk.cli_status
================================

.. py:module:: photon_platform.clerk.cli_status

.. autoapi-nested-parse::

   Click CLI commands for situational awareness (`status`, `sweep`, `media`, `focus`).



Functions
---------

.. autoapisummary::

   photon_platform.clerk.cli_status.status_cmd
   photon_platform.clerk.cli_status.sweep_cmd
   photon_platform.clerk.cli_status.media_cmd
   photon_platform.clerk.cli_status.focus_cmd


Module Contents
---------------

.. py:function:: status_cmd(path: str, children: bool, refresh: bool, as_json: bool) -> None

   Show situational awareness for any workspace, org, repo, subtree, file, or OS folder.


.. py:function:: sweep_cmd(org: str | None, dirty: bool, non_main: bool, ahead: bool, missing_docs: bool, stale_docs: bool, has_todos: bool, attention: bool, archetype: str | None, capability: str | None, query: str | None, sort_by: str, refresh: bool, as_json: bool) -> None

   Sweep repositories across all organizations using the fast mtime-cached census.


.. py:function:: media_cmd(kind: str, path: str, preset: str, pattern: str | None, no_recursive: bool, exif: bool, limit: int | None, open_viewer: bool, select_marked: bool, pin: bool, slot: str, as_json: bool) -> None

   Recursively query, preview, or visually select SVGs, images, videos, audio, and docs.


.. py:function:: focus_cmd() -> None

   Inspect and manage named Human-AI focus slots (`~/.local/state/clerk/focus.json`).


