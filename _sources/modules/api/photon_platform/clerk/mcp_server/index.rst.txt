photon_platform.clerk.mcp_server
================================

.. py:module:: photon_platform.clerk.mcp_server

.. autoapi-nested-parse::

   Zero-dependency MCP stdio server for ``photon-platform/clerk`` (``clerk mcp`` / ``clerk-mcp``).

   Supports both ``Content-Length`` framed and newline-delimited JSON-RPC 2.0 over stdio
   on Python 3.13, exposing situational awareness, workspace fleet sweeps, declarative
   action discovery/execution, recursive media indexing, todo aggregation, agent symlink
   hygiene, and bidirectional Human-AI named focus slots.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.mcp_server.TOOL_REGISTRY


Functions
---------

.. autoapisummary::

   photon_platform.clerk.mcp_server.read_rpc_message
   photon_platform.clerk.mcp_server.write_rpc_message
   photon_platform.clerk.mcp_server.handle_rpc_request
   photon_platform.clerk.mcp_server.run_stdio_jsonrpc
   photon_platform.clerk.mcp_server.call_mcp_stdio
   photon_platform.clerk.mcp_server.main


Module Contents
---------------

.. py:data:: TOOL_REGISTRY
   :type:  dict[str, tuple[collections.abc.Callable[..., dict[str, Any]], dict[str, Any]]]

.. py:function:: read_rpc_message(stream: BinaryIO) -> tuple[dict[str, Any] | None, str]

   Read one JSON-RPC message supporting both Content-Length and line-delimited framing.


.. py:function:: write_rpc_message(stream: BinaryIO, payload: dict[str, Any], mode: str = 'line') -> None

   Write a JSON-RPC response matching the client's framing mode.


.. py:function:: handle_rpc_request(msg: dict[str, Any]) -> dict[str, Any] | None

   Process one JSON-RPC 2.0 request dictionary and return a response dictionary.


.. py:function:: run_stdio_jsonrpc() -> None

   Run the MCP JSON-RPC 2.0 server loop over standard input/output.


.. py:function:: call_mcp_stdio(tool_name: str, arguments: dict[str, Any], *, server_cmd: list[str] | None = None, env: dict[str, str] | None = None, framing: str = 'framed') -> dict[str, Any]

   Execute a full MCP stdio JSON-RPC handshake + ``tools/call`` round-trip.


.. py:function:: main() -> None

   Entry point for ``clerk-mcp`` / ``clerk mcp`` stdio server.


