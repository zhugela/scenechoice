import logging
from collections.abc import Awaitable, Callable, Iterable, Sequence
from typing import Any
from uuid import uuid4

from fastapi import Request, Response
from starlette.routing import Host, Match, Mount
from starlette.types import Scope

from app.exception_handlers import error_response
from app.request_context import reset_request_id, set_request_id


logger = logging.getLogger(__name__)


def _apply_headers(response: Response, route: object) -> None:
    for header_name, header_value in getattr(route, "response_headers", {}).items():
        response.headers[header_name] = header_value


def _collect_matching_leaf_routes(
    routes: Iterable[Any],
    scope: Scope,
) -> list[object]:
    """Collect leaf routes whose path matches ``scope`` (``PARTIAL`` or ``FULL``).

    Container routes (FastAPI ``_IncludedRouter`` and Starlette ``Mount`` /
    ``Host``) are traversed rather than collected so a coarse prefix or host
    match never propagates headers to unrelated or unmatched subpaths.
    """
    matched_leaves: list[object] = []
    for candidate in routes:
        effective_contexts = getattr(candidate, "effective_route_contexts", None)
        if callable(effective_contexts):
            if candidate.matches(scope)[0] == Match.NONE:
                continue
            for context in effective_contexts():
                ctx_match, child_scope = context.matches(scope)
                if ctx_match not in (Match.PARTIAL, Match.FULL):
                    continue
                target = getattr(context, "original_route", context)
                if isinstance(target, (Mount, Host)):
                    effective_target = getattr(context, "starlette_route", None) or target
                    sub_routes = getattr(effective_target, "routes", ())
                    if sub_routes:
                        matched_leaves.extend(
                            _collect_matching_leaf_routes(
                                sub_routes, {**scope, **child_scope}
                            )
                        )
                else:
                    matched_leaves.append(target)
            continue

        if isinstance(candidate, (Mount, Host)):
            match, child_scope = candidate.matches(scope)
            if match in (Match.PARTIAL, Match.FULL) and candidate.routes:
                matched_leaves.extend(
                    _collect_matching_leaf_routes(
                        candidate.routes, {**scope, **child_scope}
                    )
                )
            continue

        matches = getattr(candidate, "matches", None)
        if callable(matches) and matches(scope)[0] in (Match.PARTIAL, Match.FULL):
            matched_leaves.append(candidate)

    return matched_leaves


def _consistent_route_headers(routes: Sequence[object]) -> dict[str, str]:
    """Return headers declared with identical values across all ``routes``."""
    if not routes:
        return {}
    first_raw = getattr(routes[0], "response_headers", {})
    if not first_raw:
        return {}
    canonical: dict[str, tuple[str, str]] = {
        key.lower(): (key, value) for key, value in first_raw.items()
    }
    for route in routes[1:]:
        other = {
            key.lower(): value
            for key, value in getattr(route, "response_headers", {}).items()
        }
        canonical = {
            lower_key: (orig_key, val)
            for lower_key, (orig_key, val) in canonical.items()
            if other.get(lower_key) == val
        }
        if not canonical:
            return {}
    return {orig_key: val for orig_key, val in canonical.values()}


def _apply_route_response_headers(request: Request, response: Response) -> None:
    route = request.scope.get("route")
    if route is not None and not isinstance(route, (Mount, Host)):
        _apply_headers(response, route)
        return

    # On 405 Method Not Allowed, Starlette's Router may record only Match.PARTIAL
    # without populating scope["route"]. Inspect matched leaf routes only and
    # apply headers that all matching operations for that path agree on.
    app = request.scope.get("app")
    matched_leaves = _collect_matching_leaf_routes(
        getattr(app, "routes", ()),
        request.scope,
    )
    for header_name, header_value in _consistent_route_headers(matched_leaves).items():
        response.headers[header_name] = header_value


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
