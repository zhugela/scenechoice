# 会话交接

> 最近更新：2026-12-29（Session 031：PR #18 架构解耦回灌 + Harness 第 6 层熵减清零；承接 Session 030 M0–M3 与六层 Harness 总集成基线）。

## 当前已验证

- **M0–M3 已落地并验证的产品与架构基线**：
  - **M0 工程底座**：FastAPI 应用装配（`app/main.py`）、统一响应信封与异常处理（`app/schemas/response.py`、`app/exception_handlers.py`）、`X-Request-ID` 链路追踪与通用路由级 `response_headers` 注入（`app/middleware.py`）。
  - **M1 故事规划 PoC**：Pydantic `StoryBlueprint`（`app/schemas/story_blueprint.py`）+ `BlueprintValidator` 十条跨字段规则（`app/services/blueprint_validator.py`）+ `StoryPlanner` 最多 3 次自动修复重试（`app/services/story_planner.py`）+ `POST /api/story-plans/preview`；固定 20 题真实 DeepSeek 评测 20/20 通过（证据沿用 2026-11-07 `evals/reports/story-planning-20261107-013109.json`）。
  - **M2 持久化与确定性推进引擎**：SQLAlchemy 2.1 + Alembic 4 个迁移（`20261115_0001`–`20261123_0004`）管理 9 张业务表（详见 `docs/generated/db-schema.md`）；SQLite 连接启用 `PRAGMA foreign_keys=ON`、`busy_timeout=5000` 及文件库 `WAL`（`app/db.py`）；覆盖 `save_blueprint` 外层事务保护、`blueprint_version=1` 双端版本闸、aware UTC 时间戳、`POST /api/stories` 的 `Idempotency-Key` 幂等回放与 `POST /api/stories/{public_id}/play` 显式提交状态机。
  - **M3 叙事旁白与最小前端**：`POST /api/stories/{public_id}/narrations/{sequence}`（含弃用兼容 `GET`）通过 `NoStoreRoute` 声明路由级 `Cache-Control: no-store`，由 `app/middleware.py` 在成功、4xx/5xx 校验或依赖错误以及 `405 Method Not Allowed` 全路径统一注入；旁白按回合锚点（`choice_selected.sequence`）缓存回放且绝不向模型泄露角色 `secret`；`GET /api/stories/{public_id}/state` 只读返回 `latest_narration` 与独立查询的 `reached_ending`；`app/static/index.html` 由 FastAPI 在 `/ui` 直接托管（零构建、零 `innerHTML`）。
- **六层 Harness 工程体系状态**：
  - **第 1–2 层（上下文路由与跨会话状态）**：`AGENTS.md`、`docs/ARCHITECTURE.md`、`docs/harness/agent-loop-playbook.md`、`docs/harness/progress.md`、`docs/harness/feature_list.json`（23 项功能）、`docs/harness/failure-catalog.md`（15 条失败模式 + 守门测试）与本文件保持同步。
  - **第 3–4 层（机械护栏与批量独立验证）**：`tests/test_architecture_guard.py`（AST 机械守护分层导入、唯一出网层、错误码单一来源及 `app/main.py` 仅导入 `app.api.*` 的 `router`）、`tests/test_migration_guard.py`（ORM 与 Alembic 零漂移）、`.github/workflows/ci.yml`、`scripts/harness_verify.py`、全量离线测试 **368 passed**。
  - **第 5–6 层（自动审查与熵减防漂移）**：`.github/workflows/ai-review.yml` + `scripts/ai_review.py`（单评论 upsert 去重 + diff 截断提示 + CI 失败诊断）；`scripts/harness_gc.py` 核心文档零断链（`broken=0`）、特性表零错误（`errors=0`）、`docs/exec-plans/active/` 待归档计划清零（`archivable_plans=0`）且 `docs/exec-plans/active/index.md` 100% 覆盖。

## 本轮改动

- **PR #18 架构解耦回灌**：在 `app/api/narrations.py` 定义 `NoStoreRoute(APIRoute)`（`response_headers = {"Cache-Control": "no-store"}`）并绑定 `router = APIRouter(..., route_class=NoStoreRoute)`，补充 `get_narration` docstring 说明 `POST` 与兼容弃用 `GET` 共享校验与错误码契约；在 `app/middleware.py` 的 `add_request_context` 中通用应用路由级 `response_headers`（含 `scope["route"]` 为空时的 `Match.PARTIAL` 405 路由扫描回退）；从 `app/main.py` 移除 `get_narration` 反向导入并恢复 `application.middleware("http")(add_request_context)` 纯净装配；在 `tests/test_narrations.py` 与 `tests/test_architecture_guard.py` 只追加 0 删行新增 5 条测试（含 `PUT`/`DELETE` 405 `no-store` 验证与 `app/main.py` `app.api.*` 导入 AST 护栏及合成违规自测）。
- **Harness 第 6 层熵减清零**：将 4 份已 `passing` 功能的执行计划（`PLAN-m2-batch10-hardening.md`、`PLAN-m2-batch11-commit-boundary.md`、`PLAN-m2-batch12-sqlite-settings.md`、`PLAN-batch17-ai-review-upsert.md`）通过 `git mv` 归档至 `docs/exec-plans/completed/`；同步刷新 `docs/exec-plans/active/index.md`（完整索引剩余 7 份待读懂门计划）与 `docs/exec-plans/completed/index.md`（完整索引全部 7 份已完成计划）；刷新本文件与 `docs/generated/db-schema.md`（反映 9 张业务表完整结构与约束）。

## 仍损坏或未验证

- **已知规则边界**：`BlueprintValidator` 第 10 条「不依赖未定义的关键道具」仍靠 Prompt + 人工评分兜底，尚无结构化道具表。
- **未自动化路径**：真实 DeepSeek 20 题评测未在 M2/M3 之后重跑（需消耗真实 token，由负责人决定何时触发）；`/ui` 页面测试基于 HTML/JS 静态契约，尚未接入自动化真实浏览器 E2E CI。
- **已登记技术债**（详见 `docs/exec-plans/tech-debt-tracker.md`）：存档与旁白接口尚无鉴权（`public_id` 即凭据）；`idempotency_records` 与 `narrations` 表尚无 TTL 清理任务；仓库根目录保留未挂载的独立原型目录 `frontend/`，待进入 M6 前与 `docs/FRONTEND.md` 统一口径。

## 下一步最佳动作

- **最高优先级未完成事项（人的掌握门，非堆新代码）**：
  1. **`sc-m1-03`（`not_started`）**：负责人完成 `docs/learning/scenechoice-m1-learning-review.md` 中的 6 项个人掌握复选与脱稿口述答辩，通过后方可解锁 M1 阶段门（`sc-m1-04`）。
  2. **M2 / M3 读懂门队列（共 10 项 `blocked`）**：`sc-m2-07/08/09/13/14` 与 `sc-m3-01/02/03/04/05` 的实现与独立变异验收均已完成，等待负责人按 `docs/learning/read-gate-m2.md` 与 `docs/learning/read-gate-m3.md`（遵循 `docs/harness/agent-loop-playbook.md` R7 / R14 / R18）逐批口述通过后转为 `passing`。
- **硬性禁令**：严禁删改既有 `tests/` 测试断言；严禁放宽 M1 阶段门或读懂门标准；未经负责人明确指令，不得私自发起消耗真实 token 的评测或越界开启新里程碑功能。

## 命令

- **启动本地服务**：`.venv/Scripts/python.exe -m uvicorn app.main:app --reload`（浏览器打开 `http://127.0.0.1:8000/ui`）
- **Windows 一键体检**：`powershell -File docs/harness/check.ps1`
- **Git Bash 一键体检（离线/沙箱跳过安装）**：`./docs/harness/init.sh --skip-install`（或 `SKIP_INSTALL=1 ./docs/harness/init.sh`）
- **批量验收（禁改/零删行/pytest/compileall/临时库 Alembic）**：`.venv/Scripts/python.exe scripts/harness_verify.py --base master --check-test-deletions`（可加 `--forbid <path>...` 与 `--json`）
- **第 6 层文档断链、特性表一致性与熵减检查**：`.venv/Scripts/python.exe scripts/harness_gc.py --check-links --check-features`（可加 `--json`）
- **标准全量测试**：`.venv/Scripts/python.exe -m pytest -q`
