# 质量文档（SceneChoice）

每个产品领域、架构层和 Harness 工程层的质量快照。用来判断"这个代码库是在变强还是变弱"，
和 `docs/harness/evaluator-rubric.md`（评单轮 agent 输出）不是一回事。

**更新时机：** 每轮重要会话结束后，或开始新里程碑前。
**评级标准：** A=验证全绿且干净可读 / B=验证通过但有少量缺口 / C=部分可用有已知缺口 / D=不可用或结构有问题。

> 2026-12-29 刷新（前次 2026-11-12），依据当前 M0–M3 代码现状、`docs/harness/progress.md`（Session 032）、`docs/harness/feature_list.json`（23 项功能：13 `passing`、10 `blocked`、0 `not_started`）与当日总集成实测：`pytest -q` **374 passed**、`compileall -q app tests scripts` 退出码 0、临时 SQLite `alembic upgrade head` + `alembic check` 无差异、`scripts/harness_verify.py --base master --check-test-deletions` 退出码 0、`scripts/harness_gc.py --check-links --check-features` 退出码 0（`broken=0`、`archivable_plans=0`、`active/index.md` 7/7 完整覆盖）。

---

## 产品领域

| 领域 | 评级 | 验证状态 | Agent 可读性 | 测试稳定性 | 关键缺口 | 上次更新 |
|------|------|---------|-------------|-----------|---------|---------|
| 蓝图结构约束（Pydantic） | A | Schema 单测全绿 | 高，字段自带约束与注释 | 稳定 | 无 | 2026-12-29 |
| 跨字段业务规则（Validator） | B | 规则单测全绿 | 中，10 条规则集中在 `validate()` | 稳定 | 第 10 条"关键道具"仍仅部分实现（无结构化 `items` 注册表）；第 8 条仅理论状态空间可达，未接实玩模拟器 | 2026-12-29 |
| DeepSeek 调用与错误分类 | A | MockTransport 单测 + `json_mode` 区分 + 单一错误映射测试 | 高 | 稳定 | 真实网络抖动路径未长期观测；真模型冒烟仍依赖人工触发 | 2026-12-29 |
| 自动修复与有限重试（规划 & 旁白） | A | 规划/旁白无效输出与 3 次耗尽单测全绿 | 高 | 稳定 | 旁白为同步等待，缺少整体壁钟超时预算（最坏 3×30s） | 2026-12-29 |
| M2 持久化、迁移与 SQLite 并发 | A | 9 业务表 + 4 迁移（`0001`–`0004`），`alembic check` 守护 + savepoint/WAL/显式提交单测全绿 | 高 | 稳定 | 多进程并发写未压测；`engine` 导入即设 WAL | 2026-12-29 |
| M2 版本契约、时间戳与幂等键 | B | `blueprint_version` / aware UTC / `Idempotency-Key` 单测与变异通过 | 高 | 稳定 | `sc-m2-08/13/14` 待负责人读懂门；`idempotency_records` 无 TTL 清理；`CancelledError` 下 key 最多挂起 10 分钟 | 2026-12-29 |
| M2/M3 玩家推进与状态恢复（`/play` & `/state`） | B | `play_engine`、`/play`、`/state`（含 `latest_narration` 与 `reached_ending`）单测与独立变异全绿 | 高 | 稳定 | `sc-m2-07/09`、`sc-m3-02/05` 待负责人读懂门（`sc-m3-05` 三项独立变异验收已完成） | 2026-12-29 |
| M3 叙事旁白与回合缓存（`narrator`） | B | `POST /narrations/{seq}` + 回合锚点缓存 + `NoStoreRoute` 声明全路径 `no-store`（含 404/405/409/422/502/503/50301）+ 秘密脱敏单测与独立变异全绿 | 高 | 稳定 | `sc-m3-01/04` 待负责人读懂门（`sc-m3-04` 三项独立变异 + 错误路径变异 V1 已完成）；旧 GET 仅标记弃用尚未下线；无鉴权、无 TTL 清理 | 2026-12-29 |
| M3 最小前端（`app/static/index.html` @ `/ui`） | B | `tests/test_frontend.py` 全绿 + 2026-11-23 真浏览器冒烟通过 | 高，单文件无构建 | 稳定 | `sc-m3-03` 待读懂门；无鉴权与限频；页面测试只查 HTML 源码，缺自动化浏览器 E2E | 2026-12-29 |
| 请求追踪与日志 | A | `X-Request-ID` 跨中间件与 Planner/Narrator 日志测试全绿 | 高 | 稳定 | 无 | 2026-12-29 |
| 20 题真实评测 | B | 2026-11-07 20/20 通过 | 中，报告在 `evals/reports/` | 未重跑（花真实 token） | 证据仍沿用 2026-11-07 本地报告，未在 M2/M3 改动后复跑 | 2026-12-29 |

## 架构层

| 层级 | 评级 | 边界执行 | Agent 可读性 | 关键缺口 | 上次更新 |
|------|------|---------|-------------|---------|---------|
| `app/api/` | A | 只做 HTTP 参数/响应与错误翻译；`tests/test_architecture_guard.py` 机械禁止引入 `httpx`/`requests` | 高 | 存档与旁白端点均无鉴权（`public_id` 即凭据） | 2026-12-29 |
| `app/services/` | A | 业务规则、事务提交与状态机集中在此；`play_engine` 与 `story_store` 解耦并由 AST 机械守护 | 高 | `BlueprintValidator.validate()` 仍较长，规则扩展需拆分 | 2026-12-29 |
| `app/models/` + `alembic/` | A | 独立存储契约（9 表 + 4 迁移），`tests/test_migration_guard.py` 与 CI `alembic check` 机械防漂移 | 高 | 缺少 `idempotency_records` / `narrations` 归档清理策略 | 2026-12-29 |
| `app/clients/` | A | 唯一出网层（AST 机械守护），按调用区分 `json_mode` | 高 | 无 | 2026-12-29 |
| `app/schemas/` | A | 纯传输形状定义；`tests/test_architecture_guard.py` 机械禁止反向 import `app/models/` 或 `app/services/` | 高 | 无 | 2026-12-29 |
| `app/errors.py` + `app/blueprint_contract.py` | A | 18 个业务错误码与 `BLUEPRINT_VERSION` 均单一来源，AST 守护零重复硬编码 | 高 | 无 | 2026-12-29 |
| `app/static/` | B | FastAPI 直接托管 `/ui`，零构建依赖 | 高 | `frontend/` 目录存在未挂载的独立 Vue/Vite 原型，与 `docs/FRONTEND.md` 口径待对齐 | 2026-12-29 |
| `scripts/` | A | 纯标准库 `ai_review.py` + `harness_verify.py` + `harness_gc.py`，均纳入 `compileall` 与单测 | 高 | 无 | 2026-12-29 |
| `evals/` | B | 固定 20 样例 + 报告契约 | 中 | 报告产物被 `.gitignore` 忽略，需按需复跑留证 | 2026-12-29 |
| `tests/` | A | `tests/conftest.py` 断网守卫 + 371 条全绿（含 10 条 AST 架构护栏、迁移护栏、OpenAPI `operationId` 唯一性、5 集/双指标/边界文本 fixtures、验收与 GC 单测） | 高 | 存在既有 Starlette `httpx` 与 Alembic `path_separator` 两条弃用警告 | 2026-12-29 |

## Harness 六层成熟度

| 层级 | 名称 | 评级 | 现有机械化/文档工件 | 当前关键缺口 | 上次更新 |
|------|------|------|---------------------|-------------|---------|
| 第 1 层 | 上下文与路由 | A | `AGENTS.md`（断链已修复）、`docs/ARCHITECTURE.md`（已刷新至 M0–M3）、`docs/generated/db-schema.md`（已同步全部 9 张业务表与 4 个迁移）、`docs/DESIGN.md`、`docs/RELIABILITY.md`、`docs/design-docs/core-beliefs.md`、`docs/harness/agent-loop-playbook.md` | `docs/FRONTEND.md` 仍保留 M6 前占位说明（当前运行时 UI 为 `/ui` 单页） | 2026-12-29 |
| 第 2 层 | 跨会话状态与交接 | A | `docs/harness/progress.md`（至 Session 032）、`docs/harness/feature_list.json`（23 项，证据与状态口径齐全）、`docs/harness/session-handoff.md`（已刷新至 2026-12-29 M0–M3 + 六层 Harness）、`docs/harness/failure-catalog.md`（15 条失败模式 + 守门测试）、`docs/exec-plans/active/index.md` & `docs/exec-plans/completed/index.md`（100% 同步） | 无结构性漂移 | 2026-12-29 |
| 第 3 层 | 机械护栏与 CI 门禁 | A | `tests/test_architecture_guard.py`（AST 守护 5 类架构边界，含 `app/main.py` 仅允许从 `app.api.*` 导入 `router`）、`tests/test_migration_guard.py`、`tests/test_retryable_status_source.py`、`tests/conftest.py` 断网守卫；`.github/workflows/ci.yml` 执行 `compileall` + 临时 SQLite `alembic upgrade head`/`check` + `harness_gc.py` + `pytest -q` | 暂未接入静态类型检查（mypy/pyright）与真实浏览器 E2E CI | 2026-12-29 |
| 第 4 层 | 独立验证与变异对抗 | A | 371 条离线测试 + `check.ps1` / `init.sh --skip-install` / `scripts/harness_verify.py` 一键批量验收 + `sc-m3-04`/`sc-m3-05`/V1/V2 独立变异全绿 | 真模型冒烟与浏览器 E2E 未自动化 | 2026-12-29 |
| 第 5 层 | 自动审查与可观测性 | B | `.github/workflows/ai-review.yml` + `scripts/ai_review.py`（PR upsert 去重 + diff 截断透明 + CI 失败诊断）、`X-Request-ID` 链路日志、`docs/harness/automation-map.md` | AI 审查结论仍需人工过滤误报；缺在线指标与告警 | 2026-12-29 |
| 第 6 层 | 熵减与防漂移 | A | `scripts/harness_gc.py` + `tests/test_harness_gc.py` 已接入 CI（核心文档断链阻断 + `feature_list.json` 一致性阻断 + 根目录/active 计划熵减摘要）；4 份已 `passing` 计划已归档至 `docs/exec-plans/completed/`，`archivable_plans=0` 且 `active/index.md` 7/7 完整覆盖 | `frontend/` 独立原型目录与 `docs/FRONTEND.md` 待进入 M6 前统一口径 | 2026-12-29 |

## 非代码域（同样算质量）

| 项 | 评级 | 说明 | 上次更新 |
|---|---|---|---|
| 负责人个人掌握 | C | M1 阶段门已于 2026-12-29 通过（`docs/learning/scenechoice-m1-learning-review.md` 6 项全勾选、`docs/learning/m1-gate-self-test.md` 6 题口述全部通过，`sc-m1-01`..`sc-m1-04` 全 `passing`）；当前待完成的是 M2/M3 共 10 项用户可见功能的读懂门口述（`docs/learning/read-gate-m2.md`、`docs/learning/read-gate-m3.md`，状态均如实保持 `blocked`） | 2026-12-29 |
| 运行环境健康 | B | CI（Ubuntu 24.04 + Python 3.12）全绿；本机共享 `.venv` 在 git worktree 下写临时目录存在权限限制，需通过本地 venv 或显式 `PYTHONPATH` + `--basetemp` 运行 | 2026-12-29 |
| 仓库卫生 | B | 根目录无中断安装垃圾；`docs/exec-plans/active/` 与 `docs/exec-plans/completed/` 已归档同步（`archivable_plans=0`、`active_index_drift=false`）；仍保留独立原型目录 `frontend/`，由 `scripts/harness_gc.py` 纳入可读熵减摘要 | 2026-12-29 |

## 变更历史

### 2026-12-29

- 变更内容：负责人完成 M1 学习清单与 6 题脱稿口述验收，M1 阶段门正式放行（`sc-m1-03`、`sc-m1-04` 置 `passing`）；落地 M3 加固与 PR #18 架构解耦回灌（`/narrations/` 经 `NoStoreRoute` + `app/middleware.py` 精确叶子路由匹配统一输出 `no-store`，消除 `app/main.py` 对 `get_narration` 反向依赖并补齐同前缀 405 反向守门与全应用 OpenAPI `operationId` 唯一性测试；`/ui` 零 `innerHTML` 与空状态/切换失败防护）、Harness 基建（`check.ps1`/`init.sh --skip-install`/`scripts/harness_verify.py` + 49 条高覆盖蓝图 fixtures）、第 3 层机械护栏（`tests/test_architecture_guard.py` 10 条 AST 守护 + `.github/workflows/ci.yml` 升级）与第 6 层熵减清零（`scripts/harness_gc.py` + 4 份已 `passing` 计划归档至 `docs/exec-plans/completed/` + `active/index.md` & `completed/index.md` 同步 + `docs/harness/session-handoff.md` 与 `docs/generated/db-schema.md` 刷新）；完成 `sc-m3-04`/`sc-m3-05`/V1/V2 共 8 项独立变异验收
- 提升：测试从 271 passed 增长至 374 passed（+103）；负责人个人掌握从 D 提升至 C（M1 阶段门通过，剩余 M2/M3 共 10 项读懂门待过）；架构边界、迁移、批量验收与核心文档/状态文件漂移全部升级为自动化机械守护
- 下降：无
- 新发现的缺口：`docs/FRONTEND.md` 与独立原型目录 `frontend/` 口径待进入 M6 前统一
- 已关闭的缺口：`AGENTS.md` 断链已修复；`docs/ARCHITECTURE.md`、`docs/harness/session-handoff.md`、`docs/generated/db-schema.md`、`docs/exec-plans/active/index.md` 与 `docs/exec-plans/completed/index.md` 历史滞后与待归档计划积压已全部清零

### 2026-11-12

- 变更内容：首次建立本文件；修复损坏的 `.venv`；铺入 harness 状态层（`docs/harness/feature_list.json` / `docs/harness/progress.md` / `docs/harness/init.sh` / 交接与评审模板）
- 提升：运行环境从"跑不起测试"恢复到 94 passed
- 下降：无
- 新发现的缺口：上述"关键道具"规则只做了一半；20 题评测未在修复后复跑
- 已关闭的缺口：根目录中断安装垃圾已清理
