#!/usr/bin/env python3
"""Layer 6 Harness GC: detect doc link drift, feature_list inconsistency, and repo entropy.

Usage:
    python scripts/harness_gc.py
    python scripts/harness_gc.py --json
    python scripts/harness_gc.py --check-links --check-features

Design principles:
- Standard library only so CI and local shells can run it with zero extra deps.
- Blocking checks (``--check-links``, ``--check-features``) fail with exit code 1
  only on concrete structural drift (broken links in core docs, invalid
  ``feature_list.json`` state).
- Advisory entropy findings (root clutter, unarchived plans in
  ``docs/exec-plans/active/``) are surfaced in the summary without breaking CI.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[1]

CORE_DOC_GLOBS: tuple[str, ...] = (
    "AGENTS.md",
    "docs/*.md",
    "docs/design-docs/*.md",
    "docs/product-specs/*.md",
    "docs/quality/*.md",
    "docs/references/*.md",
    "docs/generated/*.md",
    "docs/harness/*.md",
    "docs/exec-plans/tech-debt-tracker.md",
    "docs/exec-plans/active/index.md",
    "docs/exec-plans/completed/index.md",
)

REPO_PATH_PREFIXES: tuple[str, ...] = (
    "app/",
    "tests/",
    "scripts/",
    "docs/",
    "alembic/",
    "evals/",
    "frontend/",
    ".github/",
    "./app/",
    "./tests/",
    "./scripts/",
    "./docs/",
    "./alembic/",
    "./evals/",
    "./frontend/",
    "./.github/",
)

KNOWN_ROOT_FILES: frozenset[str] = frozenset(
    {
        "AGENTS.md",
        "CLAUDE.md",
        "Dockerfile",
        "README.md",
        "PLAN.md",
        "requirements.txt",
        "alembic.ini",
        ".gitignore",
        ".env.example",
        "pyproject.toml",
    }
)

EXPECTED_ROOT_ENTRIES: frozenset[str] = KNOWN_ROOT_FILES | frozenset(
    {
        ".git",
        ".github",
        ".venv",
        ".pytest_cache",
        ".claude",
        ".env",
        "alembic",
        "app",
        "docs",
        "evals",
        "frontend",
        "scripts",
        "tests",
    }
)

# Local runtime / generated artifacts explicitly listed in .gitignore.
# Fresh CI checkouts will not contain these paths, so references to them in
# documentation are treated as skipped artifact references rather than broken links.
IGNORED_ARTIFACT_PREFIXES: tuple[str, ...] = (
    "evals/reports",
    "evals/output",
    ".venv",
    ".pytest_cache",
    ".pytest-tmp",
    ".pytest_tmp",
    "node_modules",
    "frontend/dist",
)

TEMP_JUNK_PATTERNS: tuple[str, ...] = (
    "pip-build-tracker-*",
    "pip-install-*",
    "pip-ephem-wheel-cache-*",
    "pytest-of-*",
    ".pytest-tmp",
    ".pytest_tmp",
    ".venv.new",
    "*.tmp",
)

LOCAL_DB_PATTERNS: tuple[str, ...] = (
    "*.db",
    "*.db-wal",
    "*.db-shm",
    "*.db-journal",
)

DEFAULT_VALID_STATUSES: frozenset[str] = frozenset(
    {"not_started", "in_progress", "blocked", "passing"}
)

BACKTICK_RE = re.compile(r"`([^`\n]+)`")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
PLACEHOLDER_RE = re.compile(
    r"(<[^>]+>|\{[^}]+\}|\.\.\.|YYYY|XXXX|\$[A-Za-z_][A-Za-z0-9_]*)"
)
SYMBOL_OR_LINE_SUFFIX_RE = re.compile(r"(?:::[A-Za-z0-9_.:-]+|:[A-Za-z0-9_.-]+)$")
BATCH_PLAN_RE = re.compile(r"^PLAN-m(\d+)-batch(\d+)-", re.IGNORECASE)


@dataclass
class BrokenLink:
    file: str
    line: int
    kind: str
    raw: str
    target: str


@dataclass
class LinkCheckResult:
    checked_files: int = 0
    checked_refs: int = 0
    skipped_placeholders: int = 0
    skipped_artifacts: int = 0
    broken_links: list[BrokenLink] = field(default_factory=list)


@dataclass
class FeatureCheckResult:
    file: str = "docs/harness/feature_list.json"
    total: int = 0
    by_status: dict[str, int] = field(default_factory=dict)
    blocked_ids: list[str] = field(default_factory=list)
    not_started_ids: list[str] = field(default_factory=list)
    in_progress_ids: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class HygieneResult:
    root_junk: list[str] = field(default_factory=list)
    root_local_dbs: list[str] = field(default_factory=list)
    root_unexpected: list[str] = field(default_factory=list)
    active_plans: list[str] = field(default_factory=list)
    archivable_plans: list[dict[str, str]] = field(default_factory=list)
    active_index_drift: bool = False
    advisories: list[str] = field(default_factory=list)


def _to_posix_rel(path: Path, repo_root: Path) -> str:
    return path.resolve().relative_to(repo_root.resolve()).as_posix()


def collect_core_doc_files(repo_root: Path) -> list[Path]:
    """Return deduplicated, sorted core markdown files under ``repo_root``."""
    found: dict[Path, None] = {}
    for pattern in CORE_DOC_GLOBS:
        for match in sorted(repo_root.glob(pattern)):
            if match.is_file():
                found[match.resolve()] = None
    return sorted(found.keys(), key=lambda p: _to_posix_rel(p, repo_root))


def is_placeholder_path(target: str) -> bool:
    """Return True when ``target`` is clearly an example/template placeholder path."""
    if PLACEHOLDER_RE.search(target):
        return True
    lowered = target.lower()
    if any(token in lowered for token in ("path/to/", "/to/file", "your-", "<file")):
        return True
    return False


def is_ignored_artifact_path(clean_target: str) -> bool:
    """Return True for gitignored local runtime/eval paths absent in fresh checkouts."""
    normalized = clean_target
    while normalized.startswith("./"):
        normalized = normalized.removeprefix("./")
    normalized = normalized.rstrip("/")
    for prefix in IGNORED_ARTIFACT_PREFIXES:
        if normalized == prefix or normalized.startswith(f"{prefix}/"):
            return True
    if any(fnmatch.fnmatch(normalized, pat) for pat in LOCAL_DB_PATTERNS):
        return True
    return False


def _clean_ref_target(raw: str) -> str:
    val = raw.strip().strip("<>")
    val = val.split("#", 1)[0].strip()
    val = SYMBOL_OR_LINE_SUFFIX_RE.sub("", val)
    return val


def _extract_code_span_candidate(raw: str) -> str | None:
    """Extract a repo-relative path from an inline code span if it looks like one."""
    val = raw.strip()
    if not val or "://" in val or val.startswith("#") or val.startswith("mailto:"):
        return None
    if " " in val:
        return None
    cleaned = _clean_ref_target(val)
    if not cleaned:
        return None
    if cleaned.startswith(REPO_PATH_PREFIXES) or cleaned in KNOWN_ROOT_FILES:
        return cleaned
    return None


def _path_within_repo(candidate: Path, repo_root: Path) -> bool:
    try:
        candidate.resolve().relative_to(repo_root.resolve())
        return True
    except ValueError:
        return False


def _exists_in_repo(
    repo_root: Path,
    md_file: Path,
    target: str,
    *,
    kind: str,
) -> tuple[bool, str]:
    """Check whether ``target`` exists in ``repo_root`` (supports globs)."""
    clean = target[2:] if target.startswith("./") else target
    if "*" in clean or "?" in clean:
        if kind == "link":
            rel_matches = list(md_file.parent.glob(clean))
            if rel_matches:
                return True, clean
        return bool(list(repo_root.glob(clean))), clean

    if kind == "link":
        relative_candidate = md_file.parent / target
        if _path_within_repo(relative_candidate, repo_root) and relative_candidate.exists():
            return True, _to_posix_rel(relative_candidate, repo_root)
        root_candidate = repo_root / clean
        if _path_within_repo(root_candidate, repo_root) and root_candidate.exists():
            return True, _to_posix_rel(root_candidate, repo_root)
        return False, clean

    root_candidate = repo_root / clean
    if _path_within_repo(root_candidate, repo_root) and root_candidate.exists():
        return True, _to_posix_rel(root_candidate, repo_root)
    return False, clean


def check_doc_links(repo_root: Path) -> LinkCheckResult:
    """Check repository-relative path references across AGENTS.md and core docs."""
    result = LinkCheckResult()
    doc_files = collect_core_doc_files(repo_root)
    result.checked_files = len(doc_files)

    for md_file in doc_files:
        rel_md = _to_posix_rel(md_file, repo_root)
        text = md_file.read_text(encoding="utf-8")
        in_fence = False

        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue

            # 1. Markdown links: [label](target)
            for match in MD_LINK_RE.finditer(line):
                raw_target = match.group(1).strip()
                if (
                    not raw_target
                    or "://" in raw_target
                    or raw_target.startswith("#")
                    or raw_target.startswith("mailto:")
                ):
                    continue
                target = _clean_ref_target(raw_target)
                if not target:
                    continue
                if is_placeholder_path(target):
                    result.skipped_placeholders += 1
                    continue
                if is_ignored_artifact_path(target):
                    result.skipped_artifacts += 1
                    continue
                result.checked_refs += 1
                exists, normalized = _exists_in_repo(
                    repo_root, md_file, target, kind="link"
                )
                if not exists:
                    result.broken_links.append(
                        BrokenLink(
                            file=rel_md,
                            line=lineno,
                            kind="markdown_link",
                            raw=raw_target,
                            target=normalized,
                        )
                    )

            # 2. Inline code spans containing repo-relative paths
            for match in BACKTICK_RE.finditer(line):
                raw_code = match.group(1)
                candidate = _extract_code_span_candidate(raw_code)
                if candidate is None:
                    continue
                if is_placeholder_path(candidate):
                    result.skipped_placeholders += 1
                    continue
                if is_ignored_artifact_path(candidate):
                    result.skipped_artifacts += 1
                    continue
                result.checked_refs += 1
                exists, normalized = _exists_in_repo(
                    repo_root, md_file, candidate, kind="code_span"
                )
                if not exists:
                    result.broken_links.append(
                        BrokenLink(
                            file=rel_md,
                            line=lineno,
                            kind="code_span",
                            raw=raw_code.strip(),
                            target=normalized,
                        )
                    )

    return result


def check_feature_list(repo_root: Path) -> tuple[FeatureCheckResult, dict[str, str]]:
    """Validate ``docs/harness/feature_list.json`` consistency and return id->status map."""
    result = FeatureCheckResult()
    feature_path = repo_root / "docs" / "harness" / "feature_list.json"
    id_to_status: dict[str, str] = {}

    if not feature_path.is_file():
        result.errors.append(f"missing required state file: {result.file}")
        return result, id_to_status

    try:
        raw = feature_path.read_bytes()
    except OSError as exc:
        result.errors.append(f"{result.file}: unable to read ({exc})")
        return result, id_to_status

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        prefix = raw[: exc.start].decode("utf-8", errors="ignore")
        line = prefix.count("\n") + 1
        column = len(prefix.rsplit("\n", 1)[-1]) + 1
        bad_byte = raw[exc.start] if exc.start < len(raw) else None
        byte_label = f"0x{bad_byte:02X}" if bad_byte is not None else "EOF"
        result.errors.append(
            f"{result.file}: invalid UTF-8 at line {line}, column {column} "
            f"(byte {byte_label}; {exc})"
        )
        return result, id_to_status

    for index, char in enumerate(text):
        codepoint = ord(char)
        if char == "\ufffd" or (
            (codepoint < 0x20 and char not in {"\r", "\n", "\t"})
            or codepoint == 0x7F
        ):
            line = text.count("\n", 0, index) + 1
            previous_newline = text.rfind("\n", 0, index)
            column = index - previous_newline
            if char == "\ufffd":
                reason = "Unicode replacement character"
            else:
                reason = "illegal control character"
            result.errors.append(
                f"{result.file}: {reason} at line {line}, column {column} "
                f"(U+{codepoint:04X})"
            )
    if result.errors:
        return result, id_to_status

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        result.errors.append(
            f"{result.file}: invalid JSON at line {exc.lineno}, column {exc.colno} "
            f"({exc.msg})"
        )
        return result, id_to_status

    if not isinstance(payload, dict):
        result.errors.append(f"{result.file}: top-level value must be a JSON object")
        return result, id_to_status

    legend = payload.get("status_legend")
    if isinstance(legend, dict) and legend:
        valid_statuses = frozenset(str(k) for k in legend.keys())
    else:
        valid_statuses = DEFAULT_VALID_STATUSES

    features = payload.get("features")
    if not isinstance(features, list):
        result.errors.append(f"{result.file}: 'features' must be a list")
        return result, id_to_status

    result.total = len(features)
    seen_ids: dict[str, int] = {}

    for index, item in enumerate(features):
        prefix = f"features[{index}]"
        if not isinstance(item, dict):
            result.errors.append(f"{prefix}: entry must be an object")
            continue

        feature_id = item.get("id")
        if not isinstance(feature_id, str) or not feature_id.strip():
            result.errors.append(f"{prefix}: missing or empty 'id'")
            label = prefix
        else:
            feature_id = feature_id.strip()
            label = feature_id
            if feature_id in seen_ids:
                result.errors.append(
                    f"{feature_id}: duplicate feature id (first seen at index {seen_ids[feature_id]})"
                )
            else:
                seen_ids[feature_id] = index

        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            result.errors.append(f"{label}: missing or empty 'title'")

        status = item.get("status")
        if not isinstance(status, str) or status not in valid_statuses:
            result.errors.append(
                f"{label}: invalid status {status!r} "
                f"(allowed: {sorted(valid_statuses)})"
            )
            continue

        result.by_status[status] = result.by_status.get(status, 0) + 1
        if isinstance(feature_id, str) and feature_id.strip():
            id_to_status[feature_id] = status

        if status == "passing":
            evidence = item.get("evidence")
            valid_evidence = (
                [
                    entry.strip()
                    for entry in evidence
                    if isinstance(entry, str) and entry.strip()
                ]
                if isinstance(evidence, list)
                else []
            )
            if not valid_evidence:
                result.errors.append(
                    f"{label}: status=='passing' requires non-empty 'evidence' entries"
                )
        elif status == "blocked":
            result.blocked_ids.append(label)
            blocked_by = item.get("blocked_by")
            notes = item.get("notes")
            has_reason = (isinstance(blocked_by, str) and bool(blocked_by.strip())) or (
                isinstance(notes, str) and bool(notes.strip())
            )
            if not has_reason:
                result.errors.append(
                    f"{label}: status=='blocked' must explain why in 'blocked_by' or 'notes'"
                )
        elif status == "not_started":
            result.not_started_ids.append(label)
        elif status == "in_progress":
            result.in_progress_ids.append(label)

    rules = payload.get("rules")
    single_active = True
    if isinstance(rules, dict) and "single_active_feature" in rules:
        single_active = bool(rules["single_active_feature"])
    if single_active and len(result.in_progress_ids) > 1:
        result.errors.append(
            "single_active_feature violated: multiple features in_progress: "
            + ", ".join(result.in_progress_ids)
        )

    return result, id_to_status


def _infer_plan_feature_id(plan_name: str) -> str | None:
    match = BATCH_PLAN_RE.match(plan_name)
    if not match:
        return None
    milestone = int(match.group(1))
    batch = int(match.group(2))
    return f"sc-m{milestone}-{batch:02d}"


def scan_repo_hygiene(
    repo_root: Path,
    feature_statuses: dict[str, str],
) -> HygieneResult:
    """Scan repository root and ``docs/exec-plans/active/`` for non-blocking drift."""
    result = HygieneResult()

    for entry in sorted(repo_root.iterdir(), key=lambda p: p.name.lower()):
        name = entry.name
        if any(fnmatch.fnmatch(name, pat) for pat in TEMP_JUNK_PATTERNS):
            result.root_junk.append(name)
            continue
        if any(fnmatch.fnmatch(name, pat) for pat in LOCAL_DB_PATTERNS):
            result.root_local_dbs.append(name)
            continue
        if name not in EXPECTED_ROOT_ENTRIES:
            result.root_unexpected.append(name + ("/" if entry.is_dir() else ""))

    if result.root_junk:
        result.advisories.append(
            "root contains transient/temp entries to clean before commit: "
            + ", ".join(result.root_junk)
        )
    if result.root_unexpected:
        result.advisories.append(
            "root contains entries outside the standard M0-M3 layout: "
            + ", ".join(result.root_unexpected)
        )

    active_dir = repo_root / "docs" / "exec-plans" / "active"
    if active_dir.is_dir():
        plan_files = sorted(
            p for p in active_dir.glob("*.md") if p.name.lower() != "index.md"
        )
        result.active_plans = [p.name for p in plan_files]

        for plan_path in plan_files:
            inferred_id = _infer_plan_feature_id(plan_path.name)
            if inferred_id and feature_statuses.get(inferred_id) == "passing":
                result.archivable_plans.append(
                    {
                        "plan": f"docs/exec-plans/active/{plan_path.name}",
                        "feature_id": inferred_id,
                        "status": "passing",
                    }
                )

        if result.archivable_plans:
            names = ", ".join(item["plan"] for item in result.archivable_plans)
            result.advisories.append(
                f"{len(result.archivable_plans)} plan(s) in docs/exec-plans/active/ "
                f"correspond to passing features and can be archived to completed/: {names}"
            )

        index_path = active_dir / "index.md"
        if index_path.is_file() and plan_files:
            index_text = index_path.read_text(encoding="utf-8")
            listed = sum(1 for p in plan_files if p.name in index_text)
            if listed < len(plan_files):
                result.active_index_drift = True
                result.advisories.append(
                    f"docs/exec-plans/active/index.md lists {listed}/{len(plan_files)} "
                    "active plan file(s)"
                )

    return result


def run_gc(
    repo_root: Path,
    *,
    check_links: bool = False,
    check_features: bool = False,
) -> tuple[dict[str, Any], int]:
    """Run all Layer 6 checks and return ``(report_dict, exit_code)``."""
    repo_root = repo_root.resolve()
    link_result = check_doc_links(repo_root)
    feature_result, id_to_status = check_feature_list(repo_root)
    hygiene_result = scan_repo_hygiene(repo_root, id_to_status)

    blocking_failures: list[str] = []
    if check_links and link_result.broken_links:
        blocking_failures.append(
            f"links: {len(link_result.broken_links)} broken link(s)"
        )
    if check_features and feature_result.errors:
        blocking_failures.append(
            f"features: {len(feature_result.errors)} consistency error(s)"
        )

    ok = not blocking_failures
    report: dict[str, Any] = {
        "repo_root": repo_root.as_posix(),
        "checks": {
            "check_links": check_links,
            "check_features": check_features,
        },
        "ok": ok,
        "blocking_failures": blocking_failures,
        "links": {
            "checked_files": link_result.checked_files,
            "checked_refs": link_result.checked_refs,
            "skipped_placeholders": link_result.skipped_placeholders,
            "skipped_artifacts": link_result.skipped_artifacts,
            "broken_count": len(link_result.broken_links),
            "broken_links": [asdict(item) for item in link_result.broken_links],
        },
        "features": asdict(feature_result),
        "hygiene": asdict(hygiene_result),
    }
    return report, (0 if ok else 1)


def format_human_report(report: dict[str, Any]) -> str:
    """Render a readable drift/entropy summary for terminals and CI logs."""
    links = report["links"]
    features = report["features"]
    hygiene = report["hygiene"]

    lines: list[str] = [
        "=== SceneChoice Harness GC Report ===",
        f"Repo: {report['repo_root']}",
        "",
        "[1/3] Core Doc Links"
        + (" (blocking)" if report["checks"]["check_links"] else " (report-only)"),
        (
            f"  files={links['checked_files']} refs={links['checked_refs']} "
            f"skipped_placeholders={links['skipped_placeholders']} "
            f"skipped_artifacts={links['skipped_artifacts']} "
            f"broken={links['broken_count']}"
        ),
    ]
    for item in links["broken_links"]:
        lines.append(
            f"  - BROKEN {item['file']}:{item['line']} [{item['kind']}] "
            f"{item['raw']!r} -> {item['target']}"
        )

    status_summary = ", ".join(
        f"{k}={v}" for k, v in sorted(features["by_status"].items())
    )
    lines.extend(
        [
            "",
            "[2/3] Feature List Consistency"
            + (
                " (blocking)"
                if report["checks"]["check_features"]
                else " (report-only)"
            ),
            (
                f"  total={features['total']} ({status_summary or 'none'}) "
                f"errors={len(features['errors'])}"
            ),
        ]
    )
    for err in features["errors"]:
        lines.append(f"  - ERROR {err}")

    lines.extend(
        [
            "",
            "[3/3] Repo Root & Active Plans Entropy Summary (advisory, non-blocking)",
            (
                f"  root_junk={len(hygiene['root_junk'])} "
                f"root_local_dbs={len(hygiene['root_local_dbs'])} "
                f"root_unexpected={len(hygiene['root_unexpected'])} "
                f"active_plans={len(hygiene['active_plans'])} "
                f"archivable_plans={len(hygiene['archivable_plans'])}"
            ),
        ]
    )
    if hygiene["advisories"]:
        for note in hygiene["advisories"]:
            lines.append(f"  - ADVISORY {note}")
    else:
        lines.append("  - No entropy advisories.")

    lines.append("")
    if report["ok"]:
        lines.append("Result: PASS")
    else:
        lines.append("Result: FAIL (" + "; ".join(report["blocking_failures"]) + ")")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Layer 6 harness drift & entropy checker for SceneChoice.",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=DEFAULT_REPO_ROOT,
        help="Repository root directory (defaults to this script's repository root).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit the full report as JSON.",
    )
    parser.add_argument(
        "--check-links",
        action="store_true",
        help="Exit non-zero if broken repo-relative links exist in AGENTS.md or core docs.",
    )
    parser.add_argument(
        "--check-features",
        action="store_true",
        help="Exit non-zero if docs/harness/feature_list.json has consistency errors.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report, exit_code = run_gc(
        args.repo_root,
        check_links=args.check_links,
        check_features=args.check_features,
    )
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_human_report(report))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
