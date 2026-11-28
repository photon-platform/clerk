photon_platform.clerk.server.app
================================

.. py:module:: photon_platform.clerk.server.app

.. autoapi-nested-parse::

   FastAPI ASGI application for ``clerkd`` (Ranger-in-the-Browser + Human-AI API + SSE).



Functions
---------

.. autoapisummary::

   photon_platform.clerk.server.app.create_app


Module Contents
---------------

.. py:function:: create_app(config: photon_platform.clerk.config.ClerkConfig | None = None) -> fastapi.FastAPI

   Build and configure the FastAPI ASGI application for ``clerkd``.

   :param config: Optional :class:`ClerkConfig` override (ideal for isolated tests).

   :returns: Configured :class:`FastAPI` instance.


