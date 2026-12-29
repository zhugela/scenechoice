import logging
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import Request, Response
from starlette.routing import Match

from app.exception_handlers import error_response
from app.request_context import reset_request_id, set_request_id


logger = logging.getLogger(__name__)


def _apply_headers(response: Response, route: object) -> None:
    for header_name, header_value in getattr(route, "response_headers", {}).items():
        response.headers.setdefault(header_name, header_value)


def _apply_route_response_headers(request: Request, response: Response) -> None:
    route = request.scope.get("route")
    if route is not None:
        _apply_headers(response, route)
        return

    # On 405 Method Not Allowed, Starlette's Router may record only Match.PARTIAL
    # without populating scope["route"]; scan app routes so route-level headers
    # still apply uniformly to method-mismatch responses.
    app = request.scope.get("app")
    for candidate in getattr(app, "routes", ()):
        if candidate.matches(request.scope)[0] == Match.NONE:
            continue
        _apply_headers(response, candidate)
        effective_contexts = getattr(candidate, "effective_route_contexts", None)
        if callable(effective_contexts):
            for context in effective_contexts():
                if context.matches(request.scope)[0] != Match.NONE:
                    _apply_headers(
                        response, getattr(context, "original_route", context)
                    )


async def add_request_context(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    request_id = request.headers.get("X-Request-ID", "").strip() or uuid4().hex
    request.state.request_id = request_id
    context_token = set_request_id(request_id)

    try:
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled exception request_id=%s", request_id)
            response = error_response(
                status_code=500,
                code=500,
                message="internal server error",
            )

        _apply_route_response_headers(request, response)
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        reset_request_id(context_token)
