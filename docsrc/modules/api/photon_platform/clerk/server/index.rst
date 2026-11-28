photon_platform.clerk.server
============================

.. py:module:: photon_platform.clerk.server

.. autoapi-nested-parse::

   FastAPI + Uvicorn + SSE persistent background service (``clerkd``).



Submodules
----------

.. toctree::
   :maxdepth: 1

   /modules/api/photon_platform/clerk/server/app/index
   /modules/api/photon_platform/clerk/server/events/index
   /modules/api/photon_platform/clerk/server/highlight/index
   /modules/api/photon_platform/clerk/server/models/index


Functions
---------

.. autoapisummary::

   photon_platform.clerk.server.create_app


Package Contents
----------------

.. py:function:: create_app(config: photon_platform.clerk.config.ClerkConfig | None = None) -> fastapi.FastAPI

   Build and configure the FastAPI ASGI application for ``clerkd``.

   :param config: Optional :class:`ClerkConfig` override (ideal for isolated tests).

   :returns: Configured :class:`FastAPI` instance.


