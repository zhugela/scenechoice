"""Layer 3 mechanical guard: enforce SceneChoice's module boundaries via Python AST.

Why AST instead of runtime imports or grep:
- Pure AST inspection never triggers side effects (such as ``app/db.py`` opening
  SQLite on import) and catches every Python import form, including relative
  imports (``from ..models import Story``, ``from . import story_store``) and
  package-level attribute imports (``from app import models``).
- Business error code enforcement inspects integer literals (``ast.Constant``
  with ``type(value) is int``) so human-readable OpenAPI description strings and
  docstrings (for example ``"(40902)"`` in ``app/api/stories.py`` and
  ``app/services/play_errors.py``) are not falsely flagged while hardcoded
  runtime codes are always caught.
"""

from __future__ import annotations

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = PROJECT_ROOT / "app"
ERRORS_MODULE = APP_ROOT / "errors.py"

# All 18 business error codes currently defined in ``app/errors.py`` already
# obey single-source-of-truth: verified across ``app/**/*.py`` that zero integer
# literals matching these codes exist outside ``app/errors.py``.
# Keep this allowlist empty unless a verified non-error-code integer constant in
# ``app/`` legitimately collides with a 5-digit error code; every entry must be
# ``("app/relative/path.py", code_int)`` with a comment explaining why.
ALLOWED_ERROR_CODE_LITERAL_LOCATIONS: set[tuple[str, int]] = set()

# Minimum core codes that must remain discoverable from ``app/errors.py`` so an
# accidentally emptied errors module cannot turn the single-source guard into a
# silent no-op.
EXPECTED_CORE_ERROR_CODES = frozenset(
    {
        40001,  # PLAY_CHOICE_NOT_IN_EPISODE
        40401,  # STORY_NOT_FOUND
        40402,  # NARRATION_EVENT_NOT_FOUND
        40901,  # STORY_FINISHED
        40902,  # STORY_VERSION_UNSUPPORTED
        40903,  # IDEMPOTENCY_KEY_REUSED
        40904,  # IDEMPOTENCY_IN_PROGRESS
        42201,  # STORY_PLAN_INVALID
        42202,  # NARRATION_REJECTED
        50001,  # NO_MATCHING_ENDING
        50002,  # PLAY_ADVANCE_FALLBACK
        50003,  # STORY_ARCHIVE_CORRUPTED
        50201,  # STORY_MODEL_UNAVAILABLE
        50202,  # STORY_MODEL_REQUEST_REJECTED
        50204,  # STORY_MODEL_PROTOCOL_ERROR
        50301,  # STORY_MODEL_NOT_CONFIGURED
        50302,  # STORY_MODEL_CREDENTIALS_REJECTED
        50303,  # STORY_MODEL_INSUFFICIENT_BALANCE
    }
)

FORBIDDEN_HTTP_CLIENT_PACKAGES = ("httpx", "requests")


def _relative_posix(path: Path, root: Path = PROJECT_ROOT) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _package_parts_for_file(py_file: Path, root: Path = PROJECT_ROOT) -> list[str]:
    """Return the enclosing package parts of ``py_file``."""
    rel = py_file.resolve().relative_to(root.resolve())
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        return parts[:-1]
    return parts[:-1]


def _resolve_import_from(
    node: ast.ImportFrom,
    package_parts: list[str],
) -> list[str]:
    """Resolve an ``ImportFrom`` node to dotted module/symbol targets."""
    if node.level > 0:
        # level=1 means current package; level=2 pops one parent, etc.
        trim = node.level - 1
        if trim > len(package_parts):
            base_parts: list[str] = []
        else:
            base_parts = package_parts[: len(package_parts) - trim]
        if node.module:
            base_parts = [*base_parts, *node.module.split(".")]
        base = ".".join(base_parts)
    else:
        base = node.module or ""

    targets: list[str] = []
    if base:
        targets.append(base)
    for alias in node.names:
        if alias.name == "*":
            continue
        targets.append(f"{base}.{alias.name}" if base else alias.name)
    return targets


def collect_imports(py_file: Path, root: Path = PROJECT_ROOT) -> list[tuple[int, str]]:
    """Return ``(lineno, resolved_import_target)`` pairs from a Python source file."""
    source = py_file.read_text(encoding="utf-8")
    return collect_imports_from_source(
        source,
        package_parts=_package_parts_for_file(py_file, root),
        filename=str(py_file),
    )


def collect_imports_from_source(
    source: str,
    *,
    package_parts: list[str],
    filename: str = "<memory>",
) -> list[tuple[int, str]]:
    """Parse ``source`` and return ``(lineno, resolved_import_target)`` pairs."""
    tree = ast.parse(source, filename=filename)
    imports: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            for target in _resolve_import_from(node, package_parts):
                imports.append((node.lineno, target))
    return imports


def _matches_module_prefix(target: str, forbidden_prefix: str) -> bool:
    return target == forbidden_prefix or target.startswith(f"{forbidden_prefix}.")


def find_forbidden_imports(
    files: list[Path],
    forbidden_prefixes: tuple[str, ...],
    *,
    root: Path = PROJECT_ROOT,
) -> list[str]:
    """Return human-readable violations for any file importing forbidden prefixes."""
    violations: list[str] = []
    for py_file in sorted(files):
        rel = _relative_posix(py_file, root)
        seen: set[tuple[int, str]] = set()
        for lineno, target in collect_imports(py_file, root):
            for prefix in forbidden_prefixes:
                if _matches_module_prefix(target, prefix):
                    key = (lineno, prefix)
                    if key not in seen:
                        seen.add(key)
                        violations.append(
                            f"{rel}:{lineno} imports forbidden target '{target}' "
                            f"(rule: no '{prefix}')"
                        )
    return violations


def load_error_code_definitions(errors_file: Path = ERRORS_MODULE) -> list[tuple[str, int, int]]:
    """Extract top-level UPPER_CASE integer error code constants from ``app/errors.py``."""
    tree = ast.parse(errors_file.read_text(encoding="utf-8"), filename=str(errors_file))
    definitions: list[tuple[str, int, int]] = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            if (
                len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id.isupper()
                and isinstance(node.value, ast.Constant)
                and type(node.value.value) is int
            ):
                definitions.append((node.targets[0].id, node.value.value, node.lineno))
        elif isinstance(node, ast.AnnAssign):
            if (
                isinstance(node.target, ast.Name)
                and node.target.id.isupper()
                and isinstance(node.value, ast.Constant)
                and type(node.value.value) is int
            ):
                definitions.append((node.target.id, node.value.value, node.lineno))
    return definitions


def find_duplicate_error_code_literals(
    app_root: Path = APP_ROOT,
    errors_file: Path = ERRORS_MODULE,
    *,
    root: Path = PROJECT_ROOT,
    allowlist: set[tuple[str, int]] = ALLOWED_ERROR_CODE_LITERAL_LOCATIONS,
) -> list[str]:
    """Find hardcoded integer literals in ``app/`` that duplicate ``app/errors.py`` codes."""
    definitions = load_error_code_definitions(errors_file)
    code_to_name = {code: name for name, code, _ in definitions}
    errors_resolved = errors_file.resolve()

    violations: list[str] = []
    for py_file in sorted(app_root.rglob("*.py")):
        if py_file.resolve() == errors_resolved:
            continue
        rel = _relative_posix(py_file, root)
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and type(node.value) is int:
                code = node.value
                if code in code_to_name and (rel, code) not in allowlist:
                    violations.append(
                        f"{rel}:{node.lineno} hardcodes business error code {code} "
                        f"(import {code_to_name[code]} from app.errors instead)"
                    )
    return violations


# ---------------------------------------------------------------------------
# Repository architecture boundary guards
# ---------------------------------------------------------------------------


def test_schemas_do_not_import_models_or_services() -> None:
    """``app/schemas/`` holds transport/shape contracts only, never ORM or services."""
    schema_files = sorted((APP_ROOT / "schemas").rglob("*.py"))
    assert schema_files, "expected Python modules under app/schemas/"

    violations = find_forbidden_imports(
        schema_files,
        ("app.models", "app.services"),
    )
    assert not violations, "Schema layer boundary violated:\n" + "\n".join(violations)


def test_api_layer_does_not_import_http_clients() -> None:
    """``app/api/`` must not make direct HTTP calls via httpx or requests."""
    api_files = sorted((APP_ROOT / "api").rglob("*.py"))
    assert api_files, "expected Python modules under app/api/"

    violations = find_forbidden_imports(
        api_files,
        FORBIDDEN_HTTP_CLIENT_PACKAGES,
    )
    assert not violations, "API layer must not import HTTP clients:\n" + "\n".join(
        violations
    )


def test_only_clients_layer_imports_http_clients() -> None:
    """Outbound HTTP clients (httpx/requests) belong exclusively in ``app/clients/``."""
    clients_dir = (APP_ROOT / "clients").resolve()
    non_client_files = [
        py_file
        for py_file in sorted(APP_ROOT.rglob("*.py"))
        if clients_dir not in py_file.resolve().parents
    ]
    assert non_client_files, "expected Python modules outside app/clients/"

    violations = find_forbidden_imports(
        non_client_files,
        FORBIDDEN_HTTP_CLIENT_PACKAGES,
    )
    assert not violations, (
        "Only app/clients/ may import httpx or requests:\n" + "\n".join(violations)
    )


def test_play_engine_does_not_import_story_store() -> None:
    """``play_engine.py`` shares ``app.blueprint_contract`` and must not import ``story_store``."""
    play_engine = APP_ROOT / "services" / "play_engine.py"
    assert play_engine.is_file(), "expected app/services/play_engine.py"

    violations = find_forbidden_imports(
        [play_engine],
        ("app.services.story_store",),
    )
    assert not violations, (
        "play_engine.py must stay decoupled from story_store:\n"
        + "\n".join(violations)
    )


def test_error_codes_in_errors_module_are_unique_and_complete() -> None:
    """``app/errors.py`` must define unique business error codes including the core set."""
    definitions = load_error_code_definitions(ERRORS_MODULE)
    assert definitions, "no business error code constants found in app/errors.py"

    seen: dict[int, str] = {}
    duplicates: list[str] = []
    for name, code, lineno in definitions:
        if code in seen:
            duplicates.append(
                f"app/errors.py:{lineno} {name}={code} duplicates {seen[code]}"
            )
        else:
            seen[code] = name

    assert not duplicates, "Duplicate codes in app/errors.py:\n" + "\n".join(duplicates)
    missing = EXPECTED_CORE_ERROR_CODES - set(seen)
    assert not missing, f"Expected core error codes missing from app/errors.py: {sorted(missing)}"


def test_error_code_literals_are_single_sourced_in_errors_module() -> None:
    """No ``app/`` file outside ``app/errors.py`` may hardcode a business error code int."""
    violations = find_duplicate_error_code_literals(APP_ROOT, ERRORS_MODULE)
    assert not violations, (
        "Hardcoded business error code literals found outside app/errors.py:\n"
        + "\n".join(violations)
    )


# ---------------------------------------------------------------------------
# Self-tests proving the AST guard detects real violations (no false greens)
# ---------------------------------------------------------------------------


def test_guard_detects_relative_and_package_level_forbidden_imports(
    tmp_path: Path,
) -> None:
    schema_file = tmp_path / "app" / "schemas" / "bad.py"
    schema_file.parent.mkdir(parents=True)
    schema_file.write_text(
        "from ..models import Story\nfrom app import services\n",
        encoding="utf-8",
    )

    play_file = tmp_path / "app" / "services" / "play_engine.py"
    play_file.parent.mkdir(parents=True)
    play_file.write_text(
        "from . import story_store\nimport app.services.story_store\n",
        encoding="utf-8",
    )

    api_file = tmp_path / "app" / "api" / "bad_api.py"
    api_file.parent.mkdir(parents=True)
    api_file.write_text(
        "from httpx import AsyncClient\nimport requests\n",
        encoding="utf-8",
    )

    schema_violations = find_forbidden_imports(
        [schema_file], ("app.models", "app.services"), root=tmp_path
    )
    assert len(schema_violations) == 2

    play_violations = find_forbidden_imports(
        [play_file], ("app.services.story_store",), root=tmp_path
    )
    assert len(play_violations) == 2

    api_violations = find_forbidden_imports(
        [api_file], FORBIDDEN_HTTP_CLIENT_PACKAGES, root=tmp_path
    )
    assert len(api_violations) == 2


def test_guard_detects_hardcoded_error_code_but_allows_doc_strings(
    tmp_path: Path,
) -> None:
    app_dir = tmp_path / "app"
    api_dir = app_dir / "api"
    api_dir.mkdir(parents=True)

    errors_file = app_dir / "errors.py"
    errors_file.write_text("STORY_NOT_FOUND = 40401\n", encoding="utf-8")

    clean_route = api_dir / "ok.py"
    clean_route.write_text(
        'DESCRIPTION = "Story not found (40401)"\n',
        encoding="utf-8",
    )
    assert (
        find_duplicate_error_code_literals(app_dir, errors_file, root=tmp_path, allowlist=set())
        == []
    )

    bad_route = api_dir / "bad.py"
    bad_route.write_text(
        "def fail():\n    return {'code': 40401}\n",
        encoding="utf-8",
    )
    violations = find_duplicate_error_code_literals(
        app_dir, errors_file, root=tmp_path, allowlist=set()
    )
    assert len(violations) == 1
    assert "40401" in violations[0]
    assert "STORY_NOT_FOUND" in violations[0]


def _is_allowed_api_router_alias(asname: str | None) -> bool:
    if asname is None or asname == "router":
        return True
    return asname.endswith("_router") and len(asname) > len("_router")


def _resolve_from_module(node: ast.ImportFrom, package_parts: list[str]) -> str:
    if node.level > 0:
        trim = node.level - 1
        if trim > len(package_parts):
            base_parts: list[str] = []
        else:
            base_parts = package_parts[: len(package_parts) - trim]
        if node.module:
            base_parts = [*base_parts, *node.module.split(".")]
        return ".".join(base_parts)
    return node.module or ""


def find_main_api_import_violations(
    main_file: Path,
    *,
    root: Path = PROJECT_ROOT,
) -> list[str]:
    """Ensure ``app/main.py`` only imports ``router`` (alias ``router`` or ``*_router``) from ``app.api.*``."""
    rel = _relative_posix(main_file, root)
    package_parts = _package_parts_for_file(main_file, root)
    tree = ast.parse(main_file.read_text(encoding="utf-8"), filename=str(main_file))
    violations: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _matches_module_prefix(alias.name, "app.api"):
                    violations.append(
                        f"{rel}:{node.lineno} directly imports '{alias.name}' "
                        "(rule: import only 'router' via 'from app.api.<module> import router')"
                    )
        elif isinstance(node, ast.ImportFrom):
            base = _resolve_from_module(node, package_parts)
            if base == "app":
                for alias in node.names:
                    if alias.name in {"api", "*"}:
                        violations.append(
                            f"{rel}:{node.lineno} imports '{alias.name}' from 'app' "
                            "(rule: import only 'router' from concrete 'app.api.<module>')"
                        )
            elif base == "app.api":
                for alias in node.names:
                    violations.append(
                        f"{rel}:{node.lineno} imports '{alias.name}' from 'app.api' "
                        "(rule: import only 'router' from concrete 'app.api.<module>')"
                    )
            elif base.startswith("app.api."):
                for alias in node.names:
                    if alias.name != "router":
                        violations.append(
                            f"{rel}:{node.lineno} imports endpoint/symbol '{alias.name}' from '{base}' "
                            "(rule: app/main.py may only import 'router' from app.api.*)"
                        )
                    elif not _is_allowed_api_router_alias(alias.asname):
                        violations.append(
                            f"{rel}:{node.lineno} imports '{base}.router' as '{alias.asname}' "
                            "(rule: alias must be 'router' or '*_router')"
                        )

    return violations


def test_main_only_imports_routers_from_api_modules() -> None:
    """``app/main.py`` wires routers only and must never import concrete endpoint handlers."""
    main_file = APP_ROOT / "main.py"
    assert main_file.is_file(), "expected app/main.py"

    violations = find_main_api_import_violations(main_file)
    assert not violations, (
        "app/main.py must only import router (as router or *_router) from app.api.*:\n"
        + "\n".join(violations)
    )


def test_guard_detects_non_router_api_imports_in_main(tmp_path: Path) -> None:
    app_dir = tmp_path / "app"
    app_dir.mkdir(parents=True)
    main_file = app_dir / "main.py"

    main_file.write_text(
        (
            "from app.api.narrations import router as narrations_router\n"
            "from app.api.play import router\n"
            "from .api.stories import router as stories_router\n"
        ),
        encoding="utf-8",
    )
    assert find_main_api_import_violations(main_file, root=tmp_path) == []

    main_file.write_text(
        (
            "from app.api.narrations import get_narration, router as narrations_router\n"
            "from .api.narrations import NoStoreRoute\n"
            "from app.api.play import router as play_handler\n"
            "from app.api.stories import router as _router\n"
            "from app.api import narrations\n"
            "import app.api.narrations\n"
            "from . import api\n"
            "from app.api.story_plans import *\n"
        ),
        encoding="utf-8",
    )
    violations = find_main_api_import_violations(main_file, root=tmp_path)
    assert len(violations) == 8
    joined = "\n".join(violations)
    assert "get_narration" in joined
    assert "NoStoreRoute" in joined
    assert "play_handler" in joined
    assert "_router" in joined
