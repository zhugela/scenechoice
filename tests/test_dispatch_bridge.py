from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts import dispatch_bridge


def test_route_requires_known_control_and_role() -> None:
    with pytest.raises(dispatch_bridge.DispatchError, match="没有路由"):
        dispatch_bridge.dispatch(
            source="frontend/dev",
            target_role="dev",
            task_file=Path("missing.md"),
            dry_run=True,
        )


def test_dry_run_resolves_frontend_dev_and_builds_hermes_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    task = tmp_path / "TASK.md"
    task.write_text("目标：做一个最小验证\n", encoding="utf-8")
    target = tmp_path / "frontend-dev"
    target.mkdir()

    monkeypatch.setattr(dispatch_bridge, "repo_root", lambda _start=None: tmp_path)
    monkeypatch.setattr(dispatch_bridge, "worktree_for_branch", lambda _root, branch: target)
    monkeypatch.setattr(dispatch_bridge, "is_dirty", lambda _path: False)

    command = dispatch_bridge.dispatch(
        source="frontend/control",
        target_role="dev",
        task_file=task,
        dry_run=True,
    )
    assert command[0:3] == ["orca", "agent", "launch"]
    assert "--worktree" in command and f"path:{target.as_posix()}" in command
    assert "--surface" in command and "chat" in command
    assert "--model" in command and "gpt-6.3-astra" in command
    assert (target / "TASK.dispatch-dev.md").read_text(encoding="utf-8") == task.read_text(encoding="utf-8")


def test_dirty_target_is_blocked_without_explicit_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    task = tmp_path / "TASK.md"
    task.write_text("目标：测试\n", encoding="utf-8")
    target = tmp_path / "frontend-dev"
    target.mkdir()
    monkeypatch.setattr(dispatch_bridge, "repo_root", lambda _start=None: tmp_path)
    monkeypatch.setattr(dispatch_bridge, "worktree_for_branch", lambda _root, branch: target)
    monkeypatch.setattr(dispatch_bridge, "is_dirty", lambda _path: True)

    with pytest.raises(dispatch_bridge.DispatchError, match="未提交改动"):
        dispatch_bridge.dispatch(source="frontend/control", target_role="dev", task_file=task, dry_run=True)


def test_review_and_verify_prompt_points_at_the_dev_worktree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    task = tmp_path / "TASK.md"
    task.write_text("目标：审查桌面布局\n", encoding="utf-8")
    worktrees = {
        "frontend/review": tmp_path / "frontend-review",
        "frontend/dev": tmp_path / "frontend-dev",
    }
    for path in worktrees.values():
        path.mkdir()
    seen: list[str] = []

    monkeypatch.setattr(dispatch_bridge, "repo_root", lambda _start=None: tmp_path)

    def resolve(_root: Path, branch: str) -> Path:
        seen.append(branch)
        return worktrees[branch]

    monkeypatch.setattr(dispatch_bridge, "worktree_for_branch", resolve)
    monkeypatch.setattr(dispatch_bridge, "is_dirty", lambda _path: False)

    command = dispatch_bridge.dispatch(
        source="frontend/control",
        target_role="review",
        task_file=task,
        dry_run=True,
    )

    assert seen == ["frontend/review", "frontend/dev"]
    prompt = command[command.index("--prompt") + 1]
    assert worktrees["frontend/dev"].as_posix() in prompt
