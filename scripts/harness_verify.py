#!/usr/bin/env python3
"""一键批量验收脚本：禁改路径、测试删行、pytest、compileall 与临时库 Alembic 校验。

仅使用 Python 标准库，可在本地工作树与 CI 中直接执行。

用法示例
--------
    python scripts/harness_verify.py
    python scripts/harness_verify.py --base master --forbid app/ requirements.txt --check-test-deletions
    python scripts/harness_verify.py --base HEAD~1 --forbid app/ --check-test-deletions --json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_BASE = "master"
DEFAULT_TESTS_PREFIX = "tests"
COMPILE_TARGETS: tuple[str, ...] = ("app", "tests", "scripts")
ALEMBIC_CLEAN_MARKER = "No new upgrade operations detected"

HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
PYTEST_COUNT_RE = re.compile(
    r"\b(\d+)\s+(passed|failed|errors?|skipped|warnings?|xfailed|xpassed)\b"
)


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str  # "passed" | "failed" | "skipped"
    duration_ms: int
    summary: str
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status in {"passed", "skipped"}

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "summary": self.summary,
            "details": self.details,
        }


CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


def run_command(
    cmd: Sequence[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
    timeout: int = 300,
) -> subprocess.CompletedProcess[str]:
    """执行外部命令并捕获 UTF-8 文本输出（不抛 CalledProcessError）。"""
    executable = shutil.which(cmd[0]) or cmd[0]
    return subprocess.run(
        [executable, *cmd[1:]],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=timeout,
    )


def normalize_repo_path(path: str) -> str:
    """将路径统一成相对仓库根的 POSIX 风格（无前导 ./ 与尾部 /）。"""
    normalized = path.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.strip("/")
    return normalized


def matches_forbidden(changed_path: str, forbidden_rule: str) -> bool:
    """判断变动路径是否命中某条禁改规则（精确文件或目录前缀边界匹配）。"""
    path = normalize_repo_path(changed_path)
    rule = normalize_repo_path(forbidden_rule)
    if not path or not rule:
        return False
    return path == rule or path.startswith(f"{rule}/")


def _tail_lines(text: str, limit: int = 20) -> list[str]:
    lines = [line.rstrip("\r") for line in text.splitlines() if line.strip()]
    return lines[-limit:]


def _python_can_run_pytest(python_exe: str, env: dict[str, str], cwd: Path) -> bool:
    proc = run_command(
        [
            python_exe,
            "-c",
            "import tempfile, pytest, alembic; tempfile.TemporaryFile().close()",
        ],
        cwd=cwd,
        env=env,
        timeout=30,
    )
    return proc.returncode == 0


def _try_venv_dir(
    venv_dir: Path, base_env: dict[str, str], cwd: Path
) -> tuple[str, dict[str, str]] | None:
    candidates = [
        venv_dir / "Scripts" / "python.exe",
        venv_dir / "bin" / "python",
    ]
    candidate = next((path for path in candidates if path.is_file()), None)
    if candidate is None:
        return None
    if _python_can_run_pytest(str(candidate), base_env, cwd):
        return str(candidate), base_env

    # Windows 共享工作树 .venv 若因低完整性标签无法写临时文件，
    # 回退到其 pyvenv.cfg 指向的基础解释器并挂入同一套 site-packages。
    cfg_path = venv_dir / "pyvenv.cfg"
    site_packages = venv_dir / "Lib" / "site-packages"
    if cfg_path.is_file() and site_packages.is_dir():
        for line in cfg_path.read_text(encoding="utf-8", errors="replace").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip().lower() == "home":
                base_py = Path(value.strip()) / "python.exe"
                if base_py.is_file():
                    env = base_env.copy()
                    existing = env.get("PYTHONPATH", "")
                    sp = str(site_packages)
                    env["PYTHONPATH"] = f"{sp}{os.pathsep}{existing}" if existing else sp
                    if _python_can_run_pytest(str(base_py), env, cwd):
                        return str(base_py), env
                break
    return None


def resolve_python_and_env(
    repo_root: Path,
    explicit_python: str | None = None,
    *,
    base_env: dict[str, str] | None = None,
) -> tuple[str, dict[str, str]]:
    """选择运行验证命令的 Python 解释器与环境变量。"""
    env = (base_env if base_env is not None else os.environ).copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")

    if explicit_python:
        return explicit_python, env

    if _python_can_run_pytest(sys.executable, env, repo_root):
        return sys.executable, env

    local = _try_venv_dir(repo_root / ".venv", env, repo_root)
    if local is not None:
        return local

    git_res = run_command(
        ["git", "rev-parse", "--git-common-dir"],
        cwd=repo_root,
        env=env,
        timeout=15,
    )
    if git_res.returncode == 0 and git_res.stdout.strip():
        common_dir = Path(git_res.stdout.strip())
        if not common_dir.is_absolute():
            common_dir = (repo_root / common_dir).resolve()
        else:
            common_dir = common_dir.resolve()
        main_root = common_dir.parent
        if main_root != repo_root.resolve():
            shared = _try_venv_dir(main_root / ".venv", env, repo_root)
            if shared is not None:
                return shared

    return sys.executable, env


def resolve_diff_base(
    repo_root: Path,
    base: str,
    *,
    runner: CommandRunner = run_command,
) -> tuple[str | None, str | None]:
    """解析 --base 与 HEAD 的 merge-base；避免把主干后续无关提交算进本分支改动。"""
    proc = runner(["git", "merge-base", base, "HEAD"], cwd=repo_root)
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip().splitlines()[0].strip(), None
    error = (proc.stderr or proc.stdout).strip() or f"git merge-base {base} HEAD failed"
    return None, error


def collect_changed_files(
    repo_root: Path,
    diff_base: str,
    *,
    runner: CommandRunner = run_command,
) -> tuple[list[str], str | None]:
    """收集相对 diff_base 的全部改动文件（已提交 + 暂存 + 工作区修改 + 未跟踪文件）。"""
    diff_proc = runner(
        ["git", "-c", "core.quotepath=false", "diff", "--name-only", "--no-renames", diff_base],
        cwd=repo_root,
    )
    if diff_proc.returncode != 0:
        err = (diff_proc.stderr or diff_proc.stdout).strip() or "git diff --name-only failed"
        return [], err

    untracked_proc = runner(
        ["git", "-c", "core.quotepath=false", "ls-files", "--others", "--exclude-standard"],
        cwd=repo_root,
    )
    if untracked_proc.returncode != 0:
        err = (untracked_proc.stderr or untracked_proc.stdout).strip() or "git ls-files failed"
        return [], err

    paths: set[str] = set()
    for raw in diff_proc.stdout.splitlines() + untracked_proc.stdout.splitlines():
        normalized = normalize_repo_path(raw)
        if normalized:
            paths.add(normalized)
    return sorted(paths), None


def check_forbidden_paths(
    repo_root: Path,
    base: str,
    forbidden: Sequence[str],
    *,
    resolved_base: str | None = None,
    runner: CommandRunner = run_command,
) -> CheckResult:
    """检查相对 --base 的变动（含未跟踪文件）是否越界触碰 --forbid 路径。"""
    started = time.perf_counter()
    rules = [normalize_repo_path(item) for item in forbidden if normalize_repo_path(item)]
    if not rules:
        return CheckResult(
            name="forbid_paths",
            status="skipped",
            duration_ms=0,
            summary="no --forbid paths specified",
            details={"base": base, "forbidden": []},
        )

    diff_base = resolved_base
    if not diff_base:
        diff_base, err = resolve_diff_base(repo_root, base, runner=runner)
        if err or not diff_base:
            return CheckResult(
                name="forbid_paths",
                status="failed",
                duration_ms=int((time.perf_counter() - started) * 1000),
                summary=f"failed to resolve base ref {base!r}: {err}",
                details={"base": base, "forbidden": rules, "error": err},
            )

    changed_files, err = collect_changed_files(repo_root, diff_base, runner=runner)
    if err is not None:
        return CheckResult(
            name="forbid_paths",
            status="failed",
            duration_ms=int((time.perf_counter() - started) * 1000),
            summary=f"failed to list changed files: {err}",
            details={"base": base, "resolved_base": diff_base, "forbidden": rules, "error": err},
        )

    violations: list[dict[str, str]] = []
    for path in changed_files:
        for rule in rules:
            if matches_forbidden(path, rule):
                violations.append({"path": path, "matched_rule": rule})
                break

    duration_ms = int((time.perf_counter() - started) * 1000)
    if violations:
        offending = ", ".join(item["path"] for item in violations[:10])
        return CheckResult(
            name="forbid_paths",
            status="failed",
            duration_ms=duration_ms,
            summary=f"{len(violations)} forbidden path(s) modified: {offending}",
            details={
                "base": base,
                "resolved_base": diff_base,
                "forbidden": rules,
                "changed_count": len(changed_files),
                "violations": violations,
            },
        )

    return CheckResult(
        name="forbid_paths",
        status="passed",
        duration_ms=duration_ms,
        summary=f"0 forbidden paths touched across {len(changed_files)} changed file(s)",
        details={
            "base": base,
            "resolved_base": diff_base,
            "forbidden": rules,
            "changed_count": len(changed_files),
            "violations": [],
        },
    )


def parse_unified_diff_deletions(diff_text: str) -> list[dict[str, Any]]:
    """从 unified diff 文本中提取所有真正被删除的源码行（排除 diff 文件头）。"""
    deletions: list[dict[str, Any]] = []
    current_file = ""
    in_hunk = False
    old_line = 0

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("diff --git "):
            in_hunk = False
            parts = raw_line.split(" ", 3)
            if len(parts) >= 3 and parts[2].startswith("a/"):
                current_file = normalize_repo_path(parts[2][2:])
            continue

        hunk_match = HUNK_HEADER_RE.match(raw_line)
        if hunk_match:
            in_hunk = True
            old_line = int(hunk_match.group(1))
            continue

        if not in_hunk:
            if raw_line.startswith("--- a/"):
                current_file = normalize_repo_path(raw_line[6:])
            continue

        if raw_line.startswith("-"):
            deletions.append(
                {
                    "file": current_file,
                    "line": old_line,
                    "content": raw_line[1:],
                }
            )
            old_line += 1
        elif raw_line.startswith(" "):
            old_line += 1
        # '+'（新增行）和 '\ No newline at end of file' 不推进 old_line

    return deletions


def check_test_deletions(
    repo_root: Path,
    base: str,
    *,
    enabled: bool,
    tests_path: str = DEFAULT_TESTS_PREFIX,
    resolved_base: str | None = None,
    runner: CommandRunner = run_command,
) -> CheckResult:
    """检查 tests/ 在相对 --base 的 diff 中是否存在任何删除行。"""
    started = time.perf_counter()
    if not enabled:
        return CheckResult(
            name="test_deletions",
            status="skipped",
            duration_ms=0,
            summary="--check-test-deletions not enabled",
            details={"base": base, "tests_path": tests_path},
        )

    diff_base = resolved_base
    if not diff_base:
        diff_base, err = resolve_diff_base(repo_root, base, runner=runner)
        if err or not diff_base:
            return CheckResult(
                name="test_deletions",
                status="failed",
                duration_ms=int((time.perf_counter() - started) * 1000),
                summary=f"failed to resolve base ref {base!r}: {err}",
                details={"base": base, "tests_path": tests_path, "error": err},
            )

    proc = runner(
        [
            "git",
            "-c",
            "core.quotepath=false",
            "diff",
            "-U0",
            "--no-color",
            "--no-renames",
            diff_base,
            "--",
            tests_path,
        ],
        cwd=repo_root,
    )
    duration_ms = int((time.perf_counter() - started) * 1000)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or "git diff tests/ failed"
        return CheckResult(
            name="test_deletions",
            status="failed",
            duration_ms=duration_ms,
            summary=f"git diff {tests_path} failed: {err}",
            details={"base": base, "resolved_base": diff_base, "tests_path": tests_path, "error": err},
        )

    deletions = parse_unified_diff_deletions(proc.stdout)
    if deletions:
        affected_files = sorted({item["file"] for item in deletions if item["file"]})
        return CheckResult(
            name="test_deletions",
            status="failed",
            duration_ms=duration_ms,
            summary=f"{len(deletions)} deleted line(s) found in {tests_path}/ ({', '.join(affected_files)})",
            details={
                "base": base,
                "resolved_base": diff_base,
                "tests_path": tests_path,
                "deleted_count": len(deletions),
                "affected_files": affected_files,
                "deletions": deletions[:50],
            },
        )

    return CheckResult(
        name="test_deletions",
        status="passed",
        duration_ms=duration_ms,
        summary=f"0 deleted lines in {tests_path}/",
        details={
            "base": base,
            "resolved_base": diff_base,
            "tests_path": tests_path,
            "deleted_count": 0,
            "affected_files": [],
            "deletions": [],
        },
    )


def parse_pytest_summary(output: str) -> dict[str, int]:
    """从 pytest -q 输出中提取 passed/failed/errors/skipped/warnings 计数。"""
    counts: dict[str, int] = {}
    for line in reversed(output.splitlines()):
        matches = PYTEST_COUNT_RE.findall(line)
        if matches:
            for raw_num, raw_label in matches:
                key = raw_label
                if key == "error":
                    key = "errors"
                elif key == "warning":
                    key = "warnings"
                counts[key] = int(raw_num)
            break
    return counts


def check_pytest(
    repo_root: Path,
    python_exe: str,
    *,
    env: dict[str, str] | None = None,
    basetemp: str | None = None,
    runner: CommandRunner = run_command,
) -> CheckResult:
    """运行全量 pytest -q。"""
    started = time.perf_counter()
    cmd = [python_exe, "-m", "pytest", "-q"]
    managed_tmp: tempfile.TemporaryDirectory[str] | None = None
    try:
        if basetemp:
            cmd.extend(["--basetemp", basetemp])
        else:
            managed_tmp = tempfile.TemporaryDirectory(prefix="harness-pytest-")
            cmd.extend(["--basetemp", str(Path(managed_tmp.name) / "basetemp")])

        proc = runner(cmd, cwd=repo_root, env=env)
    finally:
        if managed_tmp is not None:
            managed_tmp.cleanup()

    duration_ms = int((time.perf_counter() - started) * 1000)
    combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
    tail = _tail_lines(combined, limit=20)
    counts = parse_pytest_summary(combined)
    summary_line = tail[-1] if tail else f"exit {proc.returncode}"

    return CheckResult(
        name="pytest",
        status="passed" if proc.returncode == 0 else "failed",
        duration_ms=duration_ms,
        summary=summary_line,
        details={
            "returncode": proc.returncode,
            "counts": counts,
            "tail": tail,
        },
    )


def check_compileall(
    repo_root: Path,
    python_exe: str,
    *,
    targets: Sequence[str] = COMPILE_TARGETS,
    env: dict[str, str] | None = None,
    runner: CommandRunner = run_command,
) -> CheckResult:
    """运行 compileall -q app tests scripts 检查全部源码字节码编译。"""
    started = time.perf_counter()
    cmd = [python_exe, "-m", "compileall", "-q", *targets]
    proc = runner(cmd, cwd=repo_root, env=env)
    duration_ms = int((time.perf_counter() - started) * 1000)
    combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part)
    tail = _tail_lines(combined, limit=20)

    if proc.returncode == 0:
        summary = f"compiled cleanly: {' '.join(targets)}"
    else:
        summary = tail[-1] if tail else f"compileall failed (exit {proc.returncode})"

    return CheckResult(
        name="compileall",
        status="passed" if proc.returncode == 0 else "failed",
        duration_ms=duration_ms,
        summary=summary,
        details={
            "targets": list(targets),
            "returncode": proc.returncode,
            "tail": tail,
        },
    )


def check_alembic(
    repo_root: Path,
    python_exe: str,
    *,
    env: dict[str, str] | None = None,
    runner: CommandRunner = run_command,
) -> CheckResult:
    """在临时 SQLite 库上执行 alembic upgrade head && alembic check，用完自动清理。"""
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="harness-alembic-") as tmp_dir:
        db_path = Path(tmp_dir) / "harness-verify.db"
        database_url = f"sqlite:///{db_path.as_posix()}"
        alembic_env = (env if env is not None else os.environ).copy()
        alembic_env["SCENECHOICE_DATABASE_URL"] = database_url

        upgrade = runner(
            [python_exe, "-m", "alembic", "upgrade", "head"],
            cwd=repo_root,
            env=alembic_env,
        )
        upgrade_output = "\n".join(part for part in (upgrade.stdout, upgrade.stderr) if part)
        if upgrade.returncode != 0:
            duration_ms = int((time.perf_counter() - started) * 1000)
            tail = _tail_lines(upgrade_output, limit=20)
            return CheckResult(
                name="alembic",
                status="failed",
                duration_ms=duration_ms,
                summary=f"alembic upgrade head failed (exit {upgrade.returncode})",
                details={
                    "step": "upgrade",
                    "database_url": database_url,
                    "upgrade_returncode": upgrade.returncode,
                    "tail": tail,
                },
            )

        check = runner(
            [python_exe, "-m", "alembic", "check"],
            cwd=repo_root,
            env=alembic_env,
        )
        duration_ms = int((time.perf_counter() - started) * 1000)
        check_output = "\n".join(part for part in (check.stdout, check.stderr) if part)
        tail = _tail_lines(check_output, limit=20)
        passed = check.returncode == 0 and ALEMBIC_CLEAN_MARKER in check_output

        if passed:
            summary = ALEMBIC_CLEAN_MARKER
        elif check.returncode != 0:
            summary = tail[-1] if tail else f"alembic check failed (exit {check.returncode})"
        else:
            summary = f"alembic check missing expected marker {ALEMBIC_CLEAN_MARKER!r}"

        return CheckResult(
            name="alembic",
            status="passed" if passed else "failed",
            duration_ms=duration_ms,
            summary=summary,
            details={
                "step": "check",
                "database_url": database_url,
                "upgrade_returncode": upgrade.returncode,
                "check_returncode": check.returncode,
                "tail": tail,
            },
        )


def _flatten_forbid(raw_forbid: Sequence[Sequence[str]] | None) -> list[str]:
    if not raw_forbid:
        return []
    result: list[str] = []
    for group in raw_forbid:
        result.extend(group)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="SceneChoice 一键批量验收脚本（禁改路径 / 测试删行 / pytest / compileall / Alembic）。"
    )
    parser.add_argument(
        "--base",
        default=DEFAULT_BASE,
        help=f"git 基准引用（默认：{DEFAULT_BASE}）",
    )
    parser.add_argument(
        "--forbid",
        action="append",
        nargs="+",
        metavar="PATH",
        help="禁止改动的路径或目录前缀，可多次传入或空格分隔（例如 --forbid app/ requirements.txt）",
    )
    parser.add_argument(
        "--check-test-deletions",
        action="store_true",
        help="检查 tests/ 在相对 --base 的 diff 中是否有删除行",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="以 JSON 格式输出结构化验收报告",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="仓库根目录（默认自动定位到脚本所在仓库根）",
    )
    parser.add_argument(
        "--python",
        default=None,
        help="显式指定运行 pytest/compileall/alembic 的 Python 解释器路径",
    )
    parser.add_argument(
        "--pytest-basetemp",
        default=None,
        help="透传给 pytest 的 --basetemp 目录（默认使用自动清理的临时目录）",
    )
    return parser


def run_verification(
    *,
    repo_root: Path,
    base: str = DEFAULT_BASE,
    forbid: Sequence[str] = (),
    check_deletions: bool = False,
    python_exe: str | None = None,
    pytest_basetemp: str | None = None,
    runner: CommandRunner = run_command,
) -> dict[str, Any]:
    """依次执行全部验收检查并返回统一结构报告。"""
    resolved_root = repo_root.resolve()
    resolved_python, py_env = resolve_python_and_env(resolved_root, explicit_python=python_exe)

    resolved_base: str | None = None
    if forbid or check_deletions:
        resolved_base, _ = resolve_diff_base(resolved_root, base, runner=runner)

    checks = [
        check_forbidden_paths(
            resolved_root,
            base,
            forbid,
            resolved_base=resolved_base,
            runner=runner,
        ),
        check_test_deletions(
            resolved_root,
            base,
            enabled=check_deletions,
            resolved_base=resolved_base,
            runner=runner,
        ),
        check_pytest(
            resolved_root,
            resolved_python,
            env=py_env,
            basetemp=pytest_basetemp,
            runner=runner,
        ),
        check_compileall(
            resolved_root,
            resolved_python,
            env=py_env,
            runner=runner,
        ),
        check_alembic(
            resolved_root,
            resolved_python,
            env=py_env,
            runner=runner,
        ),
    ]

    overall_ok = all(item.ok for item in checks)
    return {
        "ok": overall_ok,
        "repo_root": str(resolved_root),
        "base": base,
        "resolved_base": resolved_base,
        "python": resolved_python,
        "checks": [item.to_dict() for item in checks],
    }


def format_human_report(report: dict[str, Any]) -> str:
    tags = {"passed": "PASS", "failed": "FAIL", "skipped": "SKIP"}
    lines = [
        f"Harness Verify @ {report['repo_root']}",
        f"Base: {report['base']} (resolved: {report['resolved_base'] or 'n/a'})",
        f"Python: {report['python']}",
        "-" * 60,
    ]
    for check in report["checks"]:
        tag = tags.get(check["status"], check["status"].upper())
        lines.append(
            f"[{tag}] {check['name']:<15} ({check['duration_ms']}ms)  {check['summary']}"
        )
        if check["status"] == "failed":
            details = check.get("details") or {}
            for violation in details.get("violations", [])[:10]:
                lines.append(
                    f"       forbidden: {violation['path']} (rule: {violation['matched_rule']})"
                )
            for deletion in details.get("deletions", [])[:10]:
                lines.append(
                    f"       deleted: {deletion['file']}:{deletion['line']}  -{deletion['content']}"
                )
            for tail_line in details.get("tail", [])[-5:]:
                lines.append(f"       | {tail_line}")
    lines.append("-" * 60)
    lines.append("RESULT: OK" if report["ok"] else "RESULT: FAILED")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    report = run_verification(
        repo_root=args.repo_root,
        base=args.base,
        forbid=_flatten_forbid(args.forbid),
        check_deletions=args.check_test_deletions,
        python_exe=args.python,
        pytest_basetemp=args.pytest_basetemp,
    )
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_human_report(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
