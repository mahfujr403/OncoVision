"""Middleware that answers unexpected errors inside the other middleware."""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.exceptions import unhandled_exception_handler


class UnhandledErrorMiddleware(BaseHTTPMiddleware):
    """Turn an unexpected error into the standard 500 answer.

    Starlette calls a handler for `Exception` outside all other middleware.
    Its answer has no CORS headers, so the website sees only "Network Error".
    This middleware is the innermost one, so its answer gets every header.
    """

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        try:
            return await call_next(request)
        except Exception as exc:
            return await unhandled_exception_handler(request, exc)
