photon_platform.clerk.clerk
===========================

.. py:module:: photon_platform.clerk.clerk

.. autoapi-nested-parse::

   clerk



Functions
---------

.. autoapisummary::

   photon_platform.clerk.clerk.cli
   photon_platform.clerk.clerk.navigator
   photon_platform.clerk.clerk.mcp_cmd
   photon_platform.clerk.clerk.serve_cmd
   photon_platform.clerk.clerk.ui_cmd


Module Contents
---------------

.. py:function:: cli(ctx)

   A command-line tool for situational awareness and context-sensitive operations.


.. py:function:: navigator(path: str) -> None

   Launch the Clerk Navigator TUI.


.. py:function:: mcp_cmd() -> None

   Run the zero-dependency Clerk JSON-RPC 2.0 MCP server over stdio.


.. py:function:: serve_cmd(host: str | None, port: int | None, reload: bool) -> None

   Run the persistent ``clerkd`` FastAPI + Uvicorn ASGI service.


.. py:function:: ui_cmd(path: str | None, new_window: bool, slot: str | None, url: str | None, width: int, height: int) -> None

   Launch or raise the native Clerk desktop-web window (GTK3 + WebKit2GTK).


