photon_platform.clerk.server.events
===================================

.. py:module:: photon_platform.clerk.server.events

.. autoapi-nested-parse::

   Multi-tab async SSE EventBus and external ``focus.json`` mtime watcher for ``clerkd``.



Classes
-------

.. autoapisummary::

   photon_platform.clerk.server.events.EventBus


Functions
---------

.. autoapisummary::

   photon_platform.clerk.server.events.watch_focus_file


Module Contents
---------------

.. py:class:: EventBus

   In-process async fan-out bus pushing Server-Sent Events to all open tabs/windows.


   .. py:method:: bind_loop(loop: asyncio.AbstractEventLoop) -> None

      Bind the active ASGI event loop so sync worker threads can publish safely.



   .. py:method:: close_all() -> None

      Signal all active SSE subscribers to terminate cleanly on server shutdown.



   .. py:property:: subscriber_count
      :type: int


      Return number of currently connected SSE clients.


   .. py:method:: publish(event: str, payload: dict[str, Any]) -> None

      Broadcast ``(event, payload)`` safely from either async or sync worker threads.



   .. py:method:: subscribe() -> collections.abc.AsyncIterator[str]
      :async:


      Yield SSE-formatted event frames until the client disconnects.



.. py:function:: watch_focus_file(bus: EventBus, focus_path: pathlib.Path, *, poll_interval: float = 1.0) -> None
   :async:


   Poll ``focus.json`` mtime and push ``focus_updated`` SSE events on external writes.

   Detects focus updates originating from ``clerk mcp``, ``svxiv`` (``P``), or
   ``clerk focus set`` CLI invocations in separate processes.


