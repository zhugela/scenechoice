# SceneChoice Agent Guide

## 项目目的

SceneChoice 将一句灵感变成可验证、可游玩的互动剧。
Python 负责规则、状态和校验，模型只负责蓝图与旁白。

## 开工前

1. 阅读本文件和 `docs/ARCHITECTURE.md`。
2. 阅读 `docs/harness/progress.md` 和 `docs/harness/feature_list.json`。
3. 执行 `./check.sh`。
4. 每次只处理一个主目标，任务书写清目标、边界、验收和参考路径。

## 目录地图

- `app/` FastAPI、业务服务、模型、API、提示词
- `frontend/src/` Vue 前端源码
- `frontend/dist/` 前端构建产物
- `tests/` Python 测试
- `frontend/tests/` 前端契约测试
- `evals/` 固定评测集和评测运行器
- `docs/` 架构、进度、学习卡和质量证据
- `scripts/` 校验、启动和自动化脚本
- `alembic/` 数据库迁移

## 入口和命令

- FastAPI 入口 `app.main:app`
- 本地 API `python -m uvicorn app.main:app --reload`
- 后端测试 `python -m pytest -q`
- 前端检查 `cd frontend && npm run typecheck`
- 前端构建 `cd frontend && npm run build`
- 全量验证 `./check.sh`

## 修改边界

- 每个任务只改任务书列出的文件。
- 禁止为了过 CI 删除或放宽既有测试断言。
- 禁止提交密钥、`.env` 内容、数据库临时文件和构建日志。
- API、数据库、跨模块契约变化需要单独说明并增加测试。
- 前端改动必须保留 `/app` 挂载和现有 API 契约。

## 验收规则

- `./check.sh` 通过才算完成。
- 结果必须包含命令、退出码、测试数量和残余风险。
- 用户可见功能还要有浏览器或接口证据。
- 固定评测使用 `evals/` 中的同一套任务。

## Harness 六层

| 层 | 位置 |
|---|---|
| Context | 本文件、`docs/ARCHITECTURE.md`、`docs/harness/progress.md` |
| Tools | `check.sh`、pytest、npm、git |
| Permissions | 任务书边界和本文件修改规则 |
| Hooks | `.githooks/pre-commit` |
| Verification | `./check.sh` |
| Evals | `evals/` 固定任务集 |

## 会话与上下文规则（硬约束）

- **任何分支/worktree 的任何会话（control/dev/review/verify/master）一旦上下文剩余 ≤10%（或界面提示接近上限），必须先把当前状态写入 `docs/harness/progress.md` / 交接文件，再立即开新对话继续，禁止硬撑到上下文满导致压缩/截断。**
- 新任务/批次开始前先换新会话，不复用超过 100 条消息的旧 chat；跨会话状态只以仓库进度文件为准。
- 任务五维打分、L0~L3 模型分档、省 Token 规范与浏览器 ego-browser 规则见 `.agents/skills/agent-dispatch/SKILL.md` 与全局 `~/.codex/AGENTS.md`。
