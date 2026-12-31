#!/usr/bin/env python3
"""Bridge control worktrees to Orca-managed Codex agent sessions.

The Git branches are only routing labels. This module supplies the missing
execution step and keeps the handoff auditable in the target worktree.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


class DispatchError(RuntimeError):
    """Raised when a dispatch cannot be performed safely."""


@dataclass(frozen=True)
class Route:
    source: str
    target: str
    output_name: str


ROUTES = {
    ("frontend/control", "dev"): Route("frontend/control", "frontend/dev", "REPORT.frontend-dev.md"),
    ("frontend/control", "review"): Route("frontend/control", "frontend/review", "REPORT.frontend-review.md"),
    ("frontend/control", "verify"): Route("frontend/control", "frontend/verify", "VERIFY.frontend.md"),
    ("backend/control", "dev"): Route("backend/control", "backend/dev", "REPORT.backend-dev.md"),
    ("backend/control", "review"): Route("backend/control", "backend/review", "REPORT.backend-review.md"),
    ("backend/control", "verify"): Route("backend/control", "backend/verify", "VERIFY.backend.md"),
}


def repo_root(start: Path | None = None) -> Path:
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=str(start or Path.cwd()),
        check=True,
        text=True,
        capture_output=True,
        encoding="utf-8",
    )
    return Path(proc.stdout.strip()).resolve()


def worktree_for_branch(root: Path, branch: str) -> Path:
    proc = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=str(root),
        check=True,
        text=True,
        capture_output=True,
        encoding="utf-8",
    )
    path: Path | None = None
    for line in proc.stdout.splitlines() + [""]:
        if line.startswith("worktree "):
            path = Path(line[9:].strip())
        elif line.startswith("branch refs/heads/"):
            if line.removeprefix("branch refs/heads/") == branch and path is not None:
                return path.resolve()
        elif not line:
            path = None
    raise DispatchError(f"找不到分支 {branch} 对应的 worktree")


def is_dirty(path: Path) -> bool:
    proc = subprocess.run(["git", "status", "--porcelain"], cwd=str(path), text=True, capture_output=True)
    return bool(proc.stdout.strip())


def build_prompt(task_file: Path, role: str, output_name: str, source_path: Path | None = None) -> str:
    source_note = ""
    if role in {"review", "verify"} and source_path is not None:
        source_note = (
            f"真实改动来源是 {source_path.as_posix()}。请审查/验收该源 worktree 的 git diff 和报告，"
            "不要只看当前 review/verify worktree 的旧基线。\n"
        )
    return "".join(
        [
            f"你是 SceneChoice 的 {role} 工位。读取任务书 {task_file.name}，只在当前 worktree 内工作。\n",
            source_note,
            f"完成后把结果写入 {output_name}。不要切换分支，不要创建 worktree，不要提交或推送。\n",
            "遵守仓库 AGENTS.md、任务书边界和真实验证要求。若被阻塞，在报告中写清原因与证据。",
        ]
    )


def dispatch(*, source: str, target_role: str, task_file: Path, allow_dirty: bool = False, dry_run: bool = False, model: str | None = None, reasoning: str | None = None) -> list[str]:
    key = (source, target_role)
    if key not in ROUTES:
        raise DispatchError(f"没有路由 {source} -> {target_role}")
    # The task file may live outside the repository, for example in a
    # generated inbox directory. Resolve Git from the caller's control cwd.
    root = repo_root()
    route = ROUTES[key]
    target = worktree_for_branch(root, route.target)
    # Review and verify must inspect the actual dev worktree. The control
    # worktree is the dispatcher and often has a different or empty diff.
    source_branch = route.source.rsplit("/", 1)[0] + "/dev"
    source_path = worktree_for_branch(root, source_branch)
    if not task_file.exists():
        raise DispatchError(f"任务书不存在：{task_file}")
    if is_dirty(target) and not allow_dirty:
        raise DispatchError(f"目标 worktree 有未提交改动：{target}。确认后再传 --allow-dirty")
    target_task = target / f"TASK.dispatch-{target_role}.md"
    target_task.write_text(task_file.read_text(encoding="utf-8"), encoding="utf-8")
    # Launch through Orca, rather than calling codex exec directly. Orca owns
    # the parent/child workspace graph and only this path makes the session
    # visible in the app's worktree history.
    command = [
        "orca", "agent", "launch", "--agent", "codex",
        "--worktree", f"path:{target.as_posix()}",
        "--prompt", build_prompt(target_task, target_role, route.output_name, source_path),
        "--model", model or "gpt-6.3-astra", "--effort", reasoning or "low",
        "--surface", "chat", "--json",
    ]
    if dry_run:
        return command
    subprocess.run(command, cwd=str(target), check=True)
    return command


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dispatch a task from control to a role worktree")
    parser.add_argument("--source", required=True, choices=["frontend/control", "backend/control"])
    parser.add_argument("--target", required=True, choices=["dev", "review", "verify"])
    parser.add_argument("--task", required=True, type=Path)
    parser.add_argument("--allow-dirty", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--reasoning")
    args = parser.parse_args(argv)
    try:
        command = dispatch(source=args.source, target_role=args.target, task_file=args.task, allow_dirty=args.allow_dirty, dry_run=args.dry_run, model=args.model, reasoning=args.reasoning)
    except (DispatchError, subprocess.CalledProcessError) as exc:
        print(f"DISPATCH_FAIL: {exc}", file=sys.stderr)
        return 2
    print("DISPATCH_DRY_RUN" if args.dry_run else "DISPATCH_STARTED")
    print(" ".join(command))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
