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


def _without_fastapi_scratch(scope: Scope) -> dict[str, Any]:
    return {key: value for key, value in scope.items() if key != "fastapi"}


def _route_supports_method(route: object, method: str) -> bool:
    methods = getattr(route, "methods", False)
    if methods is False:
        return False
    if methods is None:
        return True
    upper_method = method.upper()
    return any(isinstance(m, str) and m.upper() == upper_method for m in methods)


def _collect_matching_leaf_routes(
    routes: Iterable[Any],
    scope: Scope,
) -> list[tuple[Match, object]]:
    """Collect ``(match_kind, leaf_route)`` pairs matching ``scope``.

    Container routes (FastAPI ``_IncludedRouter`` and Starlette ``Mount`` /
    ``Host``) are traversed rather than collected so a coarse prefix or host
    match never propagates headers to unrelated or unmatched subpaths. When a
    ``Mount`` or ``Host`` claims ``scope`` with ``Match.FULL`` (and no earlier
    leaf matched ``Match.FULL``), dispatch descends exclusively into its child
    routes with ``{**scope, **child_scope}``, mirroring Starlette's ``Router``.
    """
    full_leaves: list[tuple[Match, object]] = []
    partial_leaves: list[tuple[Match, object]] = []
    clean_scope = _without_fastapi_scratch(scope)

    for candidate in routes:
        effective_contexts = getattr(candidate, "effective_route_contexts", None)
        if callable(effective_contexts):
            if candidate.matches(clean_scope)[0] == Match.NONE:
                continue
            for context in effective_contexts():
                ctx_match, child_scope = context.matches(clean_scope)
                if ctx_match == Match.NONE:
                    continue
                target = getattr(context, "original_route", context)
                if isinstance(target, (Mount, Host)):
                    if ctx_match == Match.FULL and not full_leaves:
                        effective_target = (
                            getattr(context, "starlette_route", None) or target
                        )
                        nested_scope = {**clean_scope, **child_scope}
                        return _collect_matching_leaf_routes(
                            getattr(effective_target, "routes", ()),
                            nested_scope,
                        )
                    continue
                if ctx_match == Match.FULL:
                    full_leaves.append((Match.FULL, target))
                elif ctx_match == Match.PARTIAL:
                    partial_leaves.append((Match.PARTIAL, target))
            continue

        if isinstance(candidate, (Mount, Host)):
            match, child_scope = candidate.matches(clean_scope)
            if match == Match.FULL and not full_leaves:
                nested_scope = {**clean_scope, **child_scope}
                return _collect_matching_leaf_routes(
                    getattr(candidate, "routes", ()),
                    nested_scope,
                )
            continue

        matches = getattr(candidate, "matches", None)
        if callable(matches):
            match, _ = matches(clean_scope)
            if match == Match.FULL:
                full_leaves.append((Match.FULL, candidate))
            elif match == Match.PARTIAL:
                partial_leaves.append((Match.PARTIAL, candidate))

    return full_leaves if full_leaves else partial_leaves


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


def _apply_route_response_headers(
    request: Request,
    response: Response,
    *,
    root_app: Any,
    initial_scope: Scope,
) -> None:
    route = request.scope.get("route")
    # FastAPI/Starlette also populate scope["route"] with the first partial leaf
    # on 405; only short-circuit when the route is a leaf supporting this method.
    if (
        response.status_code != 405
        and route is not None
        and not isinstance(route, (Mount, Host))
        and _route_supports_method(route, request.method)
    ):
        _apply_headers(response, route)
        return

    matched = _collect_matching_leaf_routes(
        getattr(root_app, "routes", ()),
        initial_scope,
    )
    full_routes = [leaf for kind, leaf in matched if kind == Match.FULL]
    if full_routes:
        target_routes = full_routes
    elif response.status_code == 405:
        target_routes = [leaf for kind, leaf in matched if kind == Match.PARTIAL]
    else:
        target_routes = []

    for header_name, header_value in _consistent_route_headers(target_routes).items():
        response.headers[header_name] = header_value


async def add_request_context(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    request_id = request.headers.get("X-Request-ID", "").strip() or uuid4().hex
    request.state.request_id = request_id
    context_token = set_request_id(request_id)
    # Snapshot top-level app and routing scope before call_next mutates
    # scope["root_path"] / scope["app"] in-place when traversing a Mount.
    root_app = request.scope.get("app")
    initial_scope: Scope = {
        **_without_fastapi_scratch(request.scope),
        "root_path": request.scope.get("root_path", ""),
        "path_params": dict(request.scope.get("path_params", {})),
    }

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

        _apply_route_response_headers(
            request,
            response,
            root_app=root_app,
            initial_scope=initial_scope,
        )
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        reset_request_id(context_token)
