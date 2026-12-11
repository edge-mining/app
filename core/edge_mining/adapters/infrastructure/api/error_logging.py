"""Route class that logs the errors behind server error responses."""

from typing import Any, Callable, Coroutine

from fastapi import HTTPException, Request, Response
from fastapi.routing import APIRoute

from edge_mining.adapters.infrastructure.api.setup import ServiceContainer


class ErrorLoggingRoute(APIRoute):
    """Log, with traceback, the exceptions that endpoints turn into 5xx responses."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        """Wrap the default route handler with error logging."""
        handler = super().get_route_handler()

        async def logging_handler(request: Request) -> Response:
            try:
                return await handler(request)
            except HTTPException as e:
                container = ServiceContainer()
                if e.status_code >= 500 and container.is_initialized():
                    container.logger.error(f"{request.method} {request.url.path} failed: {e.detail}")
                raise

        return logging_handler
