"""Unit tests for Layer 6 drift & entropy checker (scripts/harness_gc.py)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "harness_gc.py"


@pytest.fixture(scope="module")
def harness_gc():
    spec = importlib.util.spec_from_file_location("harness_gc_script", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _make_minimal_repo(root: Path) -> Path:
    """Create a minimal clean synthetic repo layout under ``root``."""
    (root / "app").mkdir(parents=True, exist_ok=True)
    (root / "app" / "main.py").write_text("# app\n", encoding="utf-8")
    (root / "docs" / "harness").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "quality").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "exec-plans" / "active").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "exec-plans" / "completed").mkdir(parents=True, exist_ok=True)

    (root / "docs" / "quality" / "QUALITY_SCORE.md").write_text(
        "# Quality\n", encoding="utf-8"
    )
    (root / "docs" / "exec-plans" / "active" / "index.md").write_text(
        "# Active\n\nNone.\n", encoding="utf-8"
    )
    (root / "AGENTS.md").write_text(
        (
            "# Agents\n"
            "- Quality: `docs/quality/QUALITY_SCORE.md`\n"
            "- Entry: [app](app/main.py)\n"
            "- Template: `docs/exec-plans/active/YYYY-MM-DD-<feature-id>.md`\n"
            "- Artifact: `evals/reports/story-planning-20261107-013109.json`\n"
        ),
        encoding="utf-8",
    )
    feature_payload = {
        "project": "scenechoice",
        "rules": {
            "single_active_feature": True,
            "passing_requires_evidence": True,
        },
        "status_legend": {
            "not_started": "todo",
            "in_progress": "active",
            "blocked": "waiting",
            "passing": "verified",
        },
        "features": [
            {
                "id": "sc-m1-01",
                "title": "Baseline",
                "status": "passing",
                "evidence": ["pytest passed"],
                "notes": "done",
            },
            {
                "id": "sc-m1-02",
                "title": "Blocked item",
                "status": "blocked",
                "blocked_by": "waiting on owner read-gate",
                "evidence": [],
            },
        ],
    }
    (root / "docs" / "harness" / "feature_list.json").write_text(
        json.dumps(feature_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return root


def test_clean_repo_passes_all_checks(harness_gc, tmp_path: Path) -> None:
    repo = _make_minimal_repo(tmp_path)

    report, exit_code = harness_gc.run_gc(
        repo, check_links=True, check_features=True
    )

    assert exit_code == 0
    assert report["ok"] is True
    assert report["links"]["broken_count"] == 0
    assert report["links"]["skipped_placeholders"] >= 1
    assert report["links"]["skipped_artifacts"] >= 1
    assert report["features"]["errors"] == []


def test_broken_link_fails_check_links_but_not_check_features(
    harness_gc, tmp_path: Path
) -> None:
    repo = _make_minimal_repo(tmp_path)
    (repo / "AGENTS.md").write_text(
        "# Agents\n- Broken code: `docs/QUALITY_SCORE.md`\n- Broken md: [x](docs/nope.md)\n",
        encoding="utf-8",
    )

    report_links, code_links = harness_gc.run_gc(repo, check_links=True)
    assert code_links == 1
    assert report_links["ok"] is False
    assert report_links["links"]["broken_count"] == 2
    targets = {item["target"] for item in report_links["links"]["broken_links"]}
    assert targets == {"docs/QUALITY_SCORE.md", "docs/nope.md"}

    # Advisory report-only mode (no --check-links) still exits 0.
    _, code_report_only = harness_gc.run_gc(repo)
    assert code_report_only == 0

    # Feature check alone is unaffected by doc link failures.
    _, code_features = harness_gc.run_gc(repo, check_features=True)
    assert code_features == 0


def test_fenced_code_blocks_and_placeholders_are_ignored(
    harness_gc, tmp_path: Path
) -> None:
    repo = _make_minimal_repo(tmp_path)
    (repo / "docs" / "sample.md").write_text(
        (
            "# Sample\n"
            "Placeholder: `alembic/versions/<date>_0005.py` and `app/services/{a,b}.py`\n"
            "Line-ref: `app/main.py:1-10`, `app/main.py:create_app`, `app/main.py::health`, and [anchor](app/main.py#L1)\n"
            "```bash\n"
            "python scripts/does_not_exist.py\n"
            "```\n"
        ),
        encoding="utf-8",
    )

    result = harness_gc.check_doc_links(repo)
    assert result.broken_links == []
    assert result.skipped_placeholders >= 2


def test_feature_list_detects_passing_without_evidence_and_duplicates_and_bad_status(
    harness_gc, tmp_path: Path
) -> None:
    repo = _make_minimal_repo(tmp_path)
    bad_features = {
        "project": "scenechoice",
        "rules": {"single_active_feature": True},
        "status_legend": {
            "not_started": "todo",
            "in_progress": "active",
            "blocked": "waiting",
            "passing": "verified",
        },
        "features": [
            {
                "id": "sc-1",
                "title": "Passing with no evidence",
                "status": "passing",
                "evidence": ["   "],
            },
            {
                "id": "sc-1",
                "title": "Duplicate id",
                "status": "in_progress",
            },
            {
                "id": "sc-2",
                "title": "Second active",
                "status": "in_progress",
            },
            {
                "id": "sc-3",
                "title": "Blocked without reason",
                "status": "blocked",
                "blocked_by": "",
                "notes": "   ",
            },
            {
                "id": "sc-4",
                "title": "Unknown status",
                "status": "done",
            },
        ],
    }
    (repo / "docs" / "harness" / "feature_list.json").write_text(
        json.dumps(bad_features, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    report, exit_code = harness_gc.run_gc(repo, check_features=True)
    assert exit_code == 1
    errors = "\n".join(report["features"]["errors"])
    assert "requires non-empty 'evidence'" in errors
    assert "duplicate feature id" in errors
    assert "single_active_feature violated" in errors
    assert "must explain why" in errors
    assert "invalid status 'done'" in errors


def test_hygiene_advisories_surface_entropy_without_failing_ci_checks(
    harness_gc, tmp_path: Path
) -> None:
    repo = _make_minimal_repo(tmp_path)
    # Create root temp junk, unexpected folder, and an archivable active plan.
    (repo / "pip-install-stale").mkdir()
    (repo / "scratch-dir").mkdir()
    (repo / "docs" / "exec-plans" / "active" / "PLAN-m1-batch1-done.md").write_text(
        "# Done plan\n", encoding="utf-8"
    )

    report, exit_code = harness_gc.run_gc(
        repo, check_links=True, check_features=True
    )

    # Ordinary entropy reminders MUST NOT fail CI checks.
    assert exit_code == 0
    assert report["ok"] is True
    assert "pip-install-stale" in report["hygiene"]["root_junk"]
    assert "scratch-dir/" in report["hygiene"]["root_unexpected"]
    assert report["hygiene"]["active_index_drift"] is True
    assert len(report["hygiene"]["archivable_plans"]) == 1
    assert report["hygiene"]["archivable_plans"][0]["feature_id"] == "sc-m1-01"
    assert len(report["hygiene"]["advisories"]) >= 3


def test_cli_json_and_exit_codes_via_subprocess(tmp_path: Path) -> None:
    repo = _make_minimal_repo(tmp_path)
    proc = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "harness_gc.py"),
            "--repo-root",
            str(repo),
            "--json",
            "--check-links",
            "--check-features",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["features"]["total"] == 2
    assert payload["links"]["broken_count"] == 0


def test_missing_or_invalid_feature_list_fails_check_features(
    harness_gc, tmp_path: Path
) -> None:
    repo = _make_minimal_repo(tmp_path)
    feature_file = repo / "docs" / "harness" / "feature_list.json"
    feature_file.write_text("{not valid json", encoding="utf-8")

    report, exit_code = harness_gc.run_gc(repo, check_features=True)
    assert exit_code == 1
    assert any("invalid JSON" in err for err in report["features"]["errors"])

    feature_file.unlink()
    report_missing, exit_code_missing = harness_gc.run_gc(repo, check_features=True)
    assert exit_code_missing == 1
    assert any("missing required state file" in err for err in report_missing["features"]["errors"])


def test_ignored_dot_prefixed_artifacts_and_markdown_link(
    harness_gc, tmp_path: Path
) -> None:
    assert harness_gc.is_ignored_artifact_path(".venv/Scripts/python.exe") is True
    assert harness_gc.is_ignored_artifact_path("./.venv/bin/python") is True
    assert harness_gc.is_ignored_artifact_path("././.venv/bin/python") is True
    assert harness_gc.is_ignored_artifact_path(".pytest_cache/v") is True
    assert harness_gc.is_ignored_artifact_path(".pytest-tmp/x") is True
    assert harness_gc.is_ignored_artifact_path("app/main.py") is False

    repo = _make_minimal_repo(tmp_path)
    (repo / "docs" / "env_note.md").write_text(
        (
            "# Env Note\n"
            "- Python: [venv](.venv/Scripts/python.exe)\n"
            "- Cache: [cache](./.pytest_cache/v)\n"
            "- Temp: [tmp](.pytest-tmp/x)\n"
        ),
        encoding="utf-8",
    )

    report, exit_code = harness_gc.run_gc(
        repo, check_links=True, check_features=True
    )
    assert exit_code == 0
    assert report["ok"] is True
    assert report["links"]["broken_count"] == 0
    assert report["links"]["skipped_artifacts"] >= 4


def test_m4_root_entries_are_whitelisted(harness_gc, tmp_path: Path) -> None:
    repo = _make_minimal_repo(tmp_path)
    (repo / "Dockerfile").write_text("FROM python:3.12\n", encoding="utf-8")
    (repo / "frontend").mkdir()

    result = harness_gc.scan_repo_hygiene(repo, {})

    assert result.root_unexpected == []


def test_frontend_dist_artifacts_are_ignored_in_paths_and_doc_links(
    harness_gc, tmp_path: Path
) -> None:
    assert harness_gc.is_ignored_artifact_path("frontend/dist") is True
    assert harness_gc.is_ignored_artifact_path("frontend/dist/assets/app.js") is True
    assert harness_gc.is_ignored_artifact_path("./frontend/dist/index.html") is True

    repo = _make_minimal_repo(tmp_path)
    (repo / "docs" / "harness" / "frontend-note.md").write_text(
        "Build output: [bundle](frontend/dist/assets/app.js)\n",
        encoding="utf-8",
    )

    result = harness_gc.check_doc_links(repo)

    assert result.broken_links == []
    assert result.skipped_artifacts >= 1


def _run_feature_check_cli(repo: Path) -> tuple[int, dict[str, object]]:
    proc = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "harness_gc.py"),
            "--repo-root",
            str(repo),
            "--json",
            "--check-features",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, json.loads(proc.stdout)


@pytest.mark.parametrize("trailing", ["\n垃圾", "\n}"])
def test_feature_list_trailing_garbage_fails_with_line_and_column(
    tmp_path: Path, trailing: str
) -> None:
    repo = _make_minimal_repo(tmp_path)
    feature_file = repo / "docs" / "harness" / "feature_list.json"
    feature_file.write_text(feature_file.read_text(encoding="utf-8") + trailing, encoding="utf-8")

    exit_code, payload = _run_feature_check_cli(repo)

    assert exit_code == 1
    errors = "\n".join(payload["features"]["errors"])
    assert "invalid JSON" in errors
    assert "line " in errors and ", column " in errors


@pytest.mark.parametrize(
    ("label", "mutate", "codepoint"),
    [
        ("replacement", lambda text: text.replace("Baseline", "Base\ufffdline"), "U+FFFD"),
        ("nul", lambda text: text.replace("Baseline", "Base\x00line"), "U+0000"),
        ("bell", lambda text: text.replace("Baseline", "Base\x07line"), "U+0007"),
    ],
)
def test_feature_list_text_integrity_errors_include_location_and_codepoint(
    tmp_path: Path, label: str, mutate, codepoint: str
) -> None:
    del label
    repo = _make_minimal_repo(tmp_path)
    feature_file = repo / "docs" / "harness" / "feature_list.json"
    feature_file.write_text(mutate(feature_file.read_text(encoding="utf-8")), encoding="utf-8")

    exit_code, payload = _run_feature_check_cli(repo)

    assert exit_code == 1
    errors = "\n".join(payload["features"]["errors"])
    assert "line " in errors and ", column " in errors
    assert codepoint in errors


def test_feature_list_invalid_utf8_fails_with_line_and_column(tmp_path: Path) -> None:
    repo = _make_minimal_repo(tmp_path)
    feature_file = repo / "docs" / "harness" / "feature_list.json"
    feature_file.write_bytes(feature_file.read_bytes() + b"\n\xff")

    exit_code, payload = _run_feature_check_cli(repo)

    assert exit_code == 1
    errors = "\n".join(payload["features"]["errors"])
    assert "invalid UTF-8" in errors
    assert "line " in errors and ", column " in errors


def test_feature_list_allows_crlf_and_tab_whitespace(harness_gc, tmp_path: Path) -> None:
    repo = _make_minimal_repo(tmp_path)
    feature_file = repo / "docs" / "harness" / "feature_list.json"
    text = feature_file.read_text(encoding="utf-8")
    feature_file.write_bytes(text.replace("  ", "\t").replace("\n", "\r\n").encode("utf-8"))

    result, exit_code = harness_gc.run_gc(repo, check_features=True)

    assert exit_code == 0
    assert result["features"]["errors"] == []
