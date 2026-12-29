"""scripts/harness_verify.py 的单元测试。

验证脚本本身就是流水线的验收闸门：禁改路径、测试删行、pytest、compileall 与临时库
Alembic 校验的判定逻辑必须有独立单测钉住，不能等闸门失效后才发现。
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "harness_verify.py"


@pytest.fixture(scope="module")
def harness_verify() -> ModuleType:
    spec = importlib.util.spec_from_file_location("harness_verify_script", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        [
            "git",
            "-c",
            "user.name=Harness Test",
            "-c",
            "user.email=harness-test@example.com",
            *args,
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return proc.stdout.strip()


def _init_sample_repo(repo: Path) -> None:
    _git(repo, "init", "-b", "master")
    (repo / "app").mkdir()
    (repo / "docs").mkdir()
    (repo / "tests").mkdir()
    (repo / "app" / "main.py").write_text("VALUE = 1\n", encoding="utf-8")
    (repo / "docs" / "notes.md").write_text("line1\nline2\n", encoding="utf-8")
    (repo / "tests" / "test_demo.py").write_text(
        "def test_ok():\n    assert 1 == 1\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial commit")


def _completed(
    cmd: list[str] | tuple[str, ...],
    *,
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=list(cmd),
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


def test_matches_forbidden_respects_directory_boundaries(harness_verify: ModuleType) -> None:
    assert harness_verify.matches_forbidden("app/main.py", "app/") is True
    assert harness_verify.matches_forbidden("app/api/stories.py", "app") is True
    assert harness_verify.matches_forbidden(r"app\models\story.py", "app/") is True
    assert harness_verify.matches_forbidden("./requirements.txt", "requirements.txt") is True

    # 目录前缀不能误伤同名扩展前缀
    assert harness_verify.matches_forbidden("app_extra/main.py", "app/") is False
    assert harness_verify.matches_forbidden("requirements.txt.bak", "requirements.txt") is False
    assert harness_verify.matches_forbidden("docs/app/note.md", "app/") is False


def test_check_forbidden_paths_catches_tracked_untracked_and_respects_merge_base(
    harness_verify: ModuleType, tmp_path: Path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_sample_repo(repo)

    # 先切出特性分支，再在 master 上追加无关改动，验证 merge-base 不会把 master 的新改动算成越界
    _git(repo, "checkout", "-b", "feature")
    (repo / "docs" / "notes.md").write_text("line1\nline2\nfeature note\n", encoding="utf-8")
    _git(repo, "add", "docs/notes.md")
    _git(repo, "commit", "-m", "feature doc edit")

    _git(repo, "checkout", "master")
    (repo / "app" / "main.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(repo, "add", "app/main.py")
    _git(repo, "commit", "-m", "master app edit")

    _git(repo, "checkout", "feature")
    clean = harness_verify.check_forbidden_paths(repo, "master", ["app/"])
    assert clean.status == "passed"
    assert clean.details["violations"] == []

    # 未跟踪的新禁改文件也必须拦住
    sneaky = repo / "app" / "sneaky.py"
    sneaky.write_text("x = 1\n", encoding="utf-8")
    untracked_hit = harness_verify.check_forbidden_paths(repo, "master", ["app/"])
    assert untracked_hit.status == "failed"
    assert untracked_hit.details["violations"] == [
        {"path": "app/sneaky.py", "matched_rule": "app"}
    ]
    sneaky.unlink()

    # 工作区已跟踪的禁改文件修改也必须拦住
    (repo / "app" / "main.py").write_text("VALUE = 99\n", encoding="utf-8")
    tracked_hit = harness_verify.check_forbidden_paths(repo, "master", ["app/"])
    assert tracked_hit.status == "failed"
    assert tracked_hit.details["violations"] == [
        {"path": "app/main.py", "matched_rule": "app"}
    ]


def test_check_forbidden_paths_skips_when_empty_and_fails_on_bad_base(
    harness_verify: ModuleType, tmp_path: Path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_sample_repo(repo)

    skipped = harness_verify.check_forbidden_paths(repo, "master", [])
    assert skipped.status == "skipped"
    assert skipped.ok is True

    bad_base = harness_verify.check_forbidden_paths(repo, "nonexistent-ref", ["app/"])
    assert bad_base.status == "failed"
    assert bad_base.ok is False


def test_parse_unified_diff_deletions_ignores_headers_and_catches_double_dash_content(
    harness_verify: ModuleType,
) -> None:
    sample_diff = "\n".join(
        [
            "diff --git a/tests/test_sample.py b/tests/test_sample.py",
            "index 1111111..2222222 100644",
            "--- a/tests/test_sample.py",
            "+++ b/tests/test_sample.py",
            "@@ -10,2 +10,1 @@",
            "-    assert old == 1",
            "--- sql style comment line",
            "+    assert new == 2",
        ]
    )

    deletions = harness_verify.parse_unified_diff_deletions(sample_diff)
    assert deletions == [
        {"file": "tests/test_sample.py", "line": 10, "content": "    assert old == 1"},
        {"file": "tests/test_sample.py", "line": 11, "content": "-- sql style comment line"},
    ]


def test_check_test_deletions_with_real_git_repo(
    harness_verify: ModuleType, tmp_path: Path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_sample_repo(repo)
    _git(repo, "checkout", "-b", "feature")

    # 1) 仅追加测试行 + 删除 docs/ 行 → 必须通过
    (repo / "docs" / "notes.md").write_text("line1\n", encoding="utf-8")
    (repo / "tests" / "test_demo.py").write_text(
        "def test_ok():\n    assert 1 == 1\n\ndef test_more():\n    assert 2 == 2\n",
        encoding="utf-8",
    )
    appended = harness_verify.check_test_deletions(repo, "master", enabled=True)
    assert appended.status == "passed"
    assert appended.details["deleted_count"] == 0

    # 2) 工作区删改既有断言 → 必须失败并精确定位行号与内容
    (repo / "tests" / "test_demo.py").write_text(
        "def test_ok():\n    assert 1 == 2\n",
        encoding="utf-8",
    )
    unstaged_del = harness_verify.check_test_deletions(repo, "master", enabled=True)
    assert unstaged_del.status == "failed"
    assert unstaged_del.details["deleted_count"] == 1
    assert unstaged_del.details["deletions"][0] == {
        "file": "tests/test_demo.py",
        "line": 2,
        "content": "    assert 1 == 1",
    }

    # 3) 已提交的删行同样必须被抓到
    _git(repo, "add", "tests/test_demo.py")
    _git(repo, "commit", "-m", "weaken assertion")
    committed_del = harness_verify.check_test_deletions(repo, "master", enabled=True)
    assert committed_del.status == "failed"
    assert committed_del.details["deleted_count"] == 1

    # 4) 未启用开关时返回 skipped
    skipped = harness_verify.check_test_deletions(repo, "master", enabled=False)
    assert skipped.status == "skipped"
    assert skipped.ok is True


def test_check_pytest_parses_counts_and_forwards_basetemp(
    harness_verify: ModuleType, tmp_path: Path
) -> None:
    seen_cmds: list[list[str]] = []

    def ok_runner(cmd, *, cwd, env=None):
        seen_cmds.append(list(cmd))
        return _completed(cmd, returncode=0, stdout="...\n271 passed, 2 warnings in 11.20s\n")

    passed = harness_verify.check_pytest(
        tmp_path, "py-test", basetemp=".pytest-tmp", runner=ok_runner
    )
    assert passed.status == "passed"
    assert seen_cmds == [["py-test", "-m", "pytest", "-q", "--basetemp", ".pytest-tmp"]]
    assert passed.details["counts"] == {"passed": 271, "warnings": 2}

    def fail_runner(cmd, *, cwd, env=None):
        return _completed(cmd, returncode=1, stdout="F\n1 failed, 270 passed in 8.00s\n")

    failed = harness_verify.check_pytest(tmp_path, "py-test", runner=fail_runner)
    assert failed.status == "failed"
    assert failed.details["returncode"] == 1
    assert failed.details["counts"] == {"failed": 1, "passed": 270}


def test_check_compileall_runs_expected_targets(
    harness_verify: ModuleType, tmp_path: Path
) -> None:
    seen_cmds: list[list[str]] = []

    def ok_runner(cmd, *, cwd, env=None):
        seen_cmds.append(list(cmd))
        return _completed(cmd, returncode=0)

    passed = harness_verify.check_compileall(tmp_path, "py-test", runner=ok_runner)
    assert passed.status == "passed"
    assert seen_cmds == [["py-test", "-m", "compileall", "-q", "app", "tests", "scripts"]]

    def fail_runner(cmd, *, cwd, env=None):
        return _completed(cmd, returncode=1, stderr="SyntaxError: invalid syntax\n")

    failed = harness_verify.check_compileall(tmp_path, "py-test", runner=fail_runner)
    assert failed.status == "failed"
    assert "SyntaxError" in failed.summary


def test_check_alembic_uses_isolated_temp_sqlite_and_cleans_up(
    harness_verify: ModuleType, tmp_path: Path
) -> None:
    calls: list[tuple[list[str], str]] = []
    seen_db_paths: list[Path] = []

    def ok_runner(cmd, *, cwd, env=None):
        assert env is not None
        url = env["SCENECHOICE_DATABASE_URL"]
        calls.append((list(cmd), url))
        assert url.startswith("sqlite:///")
        db_file = Path(url.removeprefix("sqlite:///"))
        seen_db_paths.append(db_file)
        db_file.write_bytes(b"sqlite")
        if cmd[-2:] == ["upgrade", "head"]:
            return _completed(cmd, returncode=0, stdout="Running upgrade -> head\n")
        return _completed(
            cmd, returncode=0, stdout="No new upgrade operations detected.\n"
        )

    passed = harness_verify.check_alembic(tmp_path, "py-test", runner=ok_runner)
    assert passed.status == "passed"
    assert [cmd[1:] for cmd, _ in calls] == [
        ["-m", "alembic", "upgrade", "head"],
        ["-m", "alembic", "check"],
    ]
    assert calls[0][1] == calls[1][1]
    assert not seen_db_paths[0].parent.exists(), "临时 SQLite 目录必须在验收结束后自动清理"
    assert not (tmp_path / "scenechoice.db").exists()


def test_check_alembic_fails_on_upgrade_error_or_pending_drift(
    harness_verify: ModuleType, tmp_path: Path
) -> None:
    upgrade_calls: list[list[str]] = []

    def bad_upgrade(cmd, *, cwd, env=None):
        upgrade_calls.append(list(cmd))
        return _completed(cmd, returncode=1, stderr="migration boom")

    upgrade_failed = harness_verify.check_alembic(tmp_path, "py-test", runner=bad_upgrade)
    assert upgrade_failed.status == "failed"
    assert upgrade_failed.details["step"] == "upgrade"
    assert len(upgrade_calls) == 1, "upgrade 失败时不应再执行 alembic check"

    def drift_check(cmd, *, cwd, env=None):
        if cmd[-2:] == ["upgrade", "head"]:
            return _completed(cmd, returncode=0)
        return _completed(cmd, returncode=1, stderr="FAILED: New upgrade operations detected")

    drift_failed = harness_verify.check_alembic(tmp_path, "py-test", runner=drift_check)
    assert drift_failed.status == "failed"
    assert drift_failed.details["step"] == "check"


def test_cli_main_outputs_json_and_exits_zero_or_one(
    harness_verify: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    captured_kwargs: dict[str, object] = {}

    def fake_run_verification(**kwargs):
        captured_kwargs.update(kwargs)
        return {
            "ok": True,
            "repo_root": str(tmp_path),
            "base": kwargs["base"],
            "resolved_base": "abc1234",
            "python": "py-test",
            "checks": [
                {
                    "name": "forbid_paths",
                    "status": "passed",
                    "duration_ms": 5,
                    "summary": "0 forbidden paths touched",
                    "details": {},
                }
            ],
        }

    monkeypatch.setattr(harness_verify, "run_verification", fake_run_verification)

    exit_code = harness_verify.main(
        [
            "--repo-root",
            str(tmp_path),
            "--base",
            "master",
            "--forbid",
            "app/",
            "requirements.txt",
            "--forbid",
            "alembic/",
            "--check-test-deletions",
            "--json",
        ]
    )
    assert exit_code == 0
    assert captured_kwargs["forbid"] == ["app/", "requirements.txt", "alembic/"]
    assert captured_kwargs["check_deletions"] is True

    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["checks"][0]["name"] == "forbid_paths"

    monkeypatch.setattr(
        harness_verify,
        "run_verification",
        lambda **kwargs: {
            "ok": False,
            "repo_root": str(tmp_path),
            "base": "master",
            "resolved_base": "abc1234",
            "python": "py-test",
            "checks": [
                {
                    "name": "test_deletions",
                    "status": "failed",
                    "duration_ms": 3,
                    "summary": "1 deleted line(s) found",
                    "details": {
                        "deletions": [
                            {"file": "tests/test_x.py", "line": 4, "content": "assert True"}
                        ]
                    },
                }
            ],
        },
    )
    fail_code = harness_verify.main(["--check-test-deletions"])
    assert fail_code == 1
    human_out = capsys.readouterr().out
    assert "[FAIL] test_deletions" in human_out
    assert "tests/test_x.py:4" in human_out
    assert "RESULT: FAILED" in human_out
