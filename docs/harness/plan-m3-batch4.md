# 可执行计划 — M3 第 4 批：旁白生成迁移至 POST（消除有副作用 GET）

## 零、现状核实（PLAN.md 已滞后于 HEAD）

- 当前工作树 `HEAD = b5a34cc`（基线 `259 passed`）。
- 仓库根目录 `PLAN.md` 仍停留在 **M3 第 2 批（`/state` 带上 `latest_narration`）**，但该批已于 `11bed6e` 合并，随后又已落地 `fc848d1`（M3 第 3 批：最小可点前端 `/ui`）与 `e491221`（旁白可重试错误退避重试），因此不可重复施工。
- **治理提醒**：`AGENTS.md` 与 `docs/harness/feature_list.json` 中的 M1 个人掌握验收（`sc-m1-03`）及 M2/M3 多批 `blocked` 读懂门仍待负责人完成；下方计划为**代码侧**下一件最应落地的单一最小切片。
- **选题依据**：`docs/harness/progress.md`（Session 022）与 `docs/learning/read-gate-m3.md` 已定级 P2 隐患——`GET /api/stories/{public_id}/narrations/{sequence}` 首次调用会写库并消费模型 token，且已明确处置方案为「改 POST，最晚在前端联调前完成；在此之前给 GET 加 `Cache-Control: no-store`」。如今最小前端 `app/static/index.html:236` 已上线并正在直接调用该 `GET` 端点，应立即收口。

---

## 一、目标（一句话）

新增 `POST /api/stories/{public_id}/narrations/{sequence}` 承载旁白生成与缓存回放、把最小前端切换为 `POST`，并为兼容的旧 `GET` 端点补上 `Cache-Control: no-store` 与 `deprecated=True`，消除有副作用 GET 的误计费与缓存风险。

---

## 二、步骤（每条一句话）

1. 在 `app/api/narrations.py` 抽取共享处理逻辑并新增 `POST /api/stories/{public_id}/narrations/{sequence}`，复用 `narrator.generate()`、既有错误映射与 `NarrationResponse`，对首次生成与缓存回放均返回 `200` 并附带 `Cache-Control: no-store`。
2. 在 `app/api/narrations.py` 保留旧 `GET /api/stories/{public_id}/narrations/{sequence}` 兼容路由，标记 `deprecated=True` 并统一设置 `Cache-Control: no-store`，避免浏览器预取或代理缓存带副作用的 200 响应。
3. 更新 `app/static/index.html` 的 `narrate()`（约第 236 行）与页脚接口说明（约第 94 行），改为以 `POST` 调用 `/api/stories/{id}/narrations/{seq}`，不再由前端触发有副作用的 `GET`。
4. 在 `tests/test_narrations.py` 仅追加测试（不改既有断言），覆盖 `POST` 首次生成落库、二次 `POST` 命中缓存不调模型、同回合不同 sequence 共享回合锚点、404/409/422/503 错误码一致，以及 `POST` 与旧 `GET` 均返回 `Cache-Control: no-store` 且 OpenAPI 标记旧 `GET` 为 `deprecated`。
5. 在 `tests/test_frontend.py` 追加断言确认 `/ui` 改用 `POST` 请求 `/narrations/`，并在验收通过后同步更新 `PLAN.md`、`docs/harness/progress.md`、`docs/harness/feature_list.json`（新增 `sc-m3-04` 按 R14 置 `blocked` 等读懂门）与 `docs/learning/read-gate-m3.md`。

---

## 三、要碰的文件

- **源码**：
  - `app/api/narrations.py`
  - `app/static/index.html`
- **测试（只追加，不删改已有断言）**：
  - `tests/test_narrations.py`
  - `tests/test_frontend.py`
- **计划与状态文档（实现与验收完成后同步）**：
  - `PLAN.md`
  - `docs/harness/progress.md`
  - `docs/harness/feature_list.json`
  - `docs/learning/read-gate-m3.md`
- **禁改清单**：
  - `app/services/play_engine.py`、`app/services/blueprint_validator.py`、`app/schemas/story_blueprint.py`、`app/services/story_planner.py`
  - `app/services/narrator.py`（本批只改 HTTP 入口与前端调用方式，不动生成/缓存/重试核心）
  - `app/models/`、`alembic/`、`requirements.txt`、任何既有测试断言

---

## 四、验收标准

1. **全量与编译**：`.venv/Scripts/python.exe -m pytest -q` ≥ `264 passed`（基线 `259`，净增 ≥5），`.venv/Scripts/python.exe -m compileall -q app tests` 通过，`git diff -U0 tests/` 无旧断言删除行。
2. **功能与契约断言**：
   - `POST /api/stories/{public_id}/narrations/{sequence}` 首次请求生成并落库（`narrations` 表 1 行），同回合再次 `POST`（含同一回合不同 `sequence`）命中缓存、返回相同回合锚点与文本且模型调用次数不变；
   - `POST` 在存档不存在（404/40401）、事件不存在（404/40402）、版本不支持（409/40902）、3 次校验失败（422/42202）、上游永久错误（503/50302）时返回与既有一致的错误码；
   - `POST` 与旧 `GET` 响应均带 `Cache-Control: no-store`，且 OpenAPI schema 中旧 `GET` 具有 `deprecated: true`；
   - `/ui` 页面不再以 `GET` 调 `/narrations/`，改为 `POST`。
3. **变异测试（≥2 条，验收方独立执行，必须变红并还原零残留）**：
   - 去掉 `Cache-Control: no-store` 响应头 → 响应头测试变红；
   - 将 `app/static/index.html` 改回 `api.get(.../narrations/...)` → `tests/test_frontend.py` 变红；
   - 破坏 `POST` 路由映射或缓存回放 → `POST` 新增用例变红。
4. **禁改与流程**：禁改清单 `git diff --stat` 为空；按 R14 将新功能在 `feature_list.json` 记为 `blocked`（等读懂门），并按 R18 输出「三问自检」。
