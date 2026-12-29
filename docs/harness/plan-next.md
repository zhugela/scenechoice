# 可执行计划 — M3 第 5 批：`/state` 带出已达成结局并在 `/ui` 渲染结局卡片

## 零、现状核实（HEAD = `ed64e34`）

- 当前工作树分支 `zhugela/流水线-总控`，`HEAD = ed64e34`（`feat(m3): 用 POST 生成和回放旁白，弃用兼容 GET`），已合入 M3 第 4 批（`sc-m3-04`）；实测用例收集 `266 tests`（`docs/harness/progress.md` Session 027 实跑基线 `266 passed`）。
- 当前 M3 闭环已具备：生成并存档（`POST /api/stories` + 幂等键）、读状态含最近旁白（`GET /api/stories/{id}/state`）、推进（`POST /api/stories/{id}/play`）、生成/回放旁白（`POST /api/stories/{id}/narrations/{seq}`）以及最小前端 `/ui`（`app/static/index.html`）。
- **治理提醒**：`sc-m1-03`（M1 负责人个人掌握验收）、`sc-m3-04` 的独立变异验收，以及 M2/M3 多批 `blocked` 读懂门（`read-gate-m2.md`、`read-gate-m3.md`）仍待负责人/验收方完成；`read-gate-m3.md` 中旧 GET 下线/限频、90s 旁白总超时预算与 `secret`/归属方案均属待拍板项，本批不越权代决。
- **选题依据**：核心产品承诺是「每条故事都能玩到可达成且有区分的结局」（`docs/PRODUCT_SENSE.md`）。但核实 `HEAD` 代码发现：
  1. `GET /api/stories/{public_id}/state`（`app/schemas/stories.py:74-81`、`app/services/story_store.py:384-427`）没有返回已达成的结局信息；
  2. `app/static/index.html:234-236` 仅在推进瞬间用 `insertAdjacentHTML` 拼接原始内部键 `结局：${outcome.ending_key}`（缺标题/类别/摘要，且有未转义 HTML 拼接隐患），玩家刷新或重新打开已完结存档时（`index.html:204-207`）结局信息彻底消失，只剩一句「这个故事已经结局了。」。

---

## 一、目标（一句话）

在只读接口 `GET /api/stories/{public_id}/state` 中按 `ending_reached` 事件日志补充已达成结局 `reached_ending`（标题、摘要、类别与 `ending_key`，不暴露 `conditions`），并让 `/ui` 在独立卡片区安全渲染结局、刷新不丢。

---

## 二、步骤（每条一句话）

1. 在 `app/schemas/stories.py` 新增 `ReachedEnding`（字段 `ending_key`、`title`、`summary`、`category`，不含 `conditions`/`priority`），并在 `StoryStateData` 增加向后兼容字段 `reached_ending: ReachedEnding | None = None`。
2. 在 `app/services/story_store.py` 扩展 `StoryStateSnapshot` 增加 `reached_ending: Ending | None = None`，并在 `load_story_state` 中按 `story_state_changes.event_type == 'ending_reached'` 倒序取最新一条事件再反查对应 `Ending` 行（不依赖 `recent_changes` 截断窗口、不按当前指标重算、绝不触发模型或写库）。
3. 在 `app/api/stories.py` 的 `get_story_state` 中将 `loaded.reached_ending` 映射为 `ReachedEnding`（未达成结局时为 `null`），保持既有字段与 404/40401 行为不变。
4. 在 `app/static/index.html` 新增独立结局容器 `#ending`，在 `render()` 中用 `textContent` 安全渲染 `storyState.reached_ending` 的标题、类别与摘要，在 `openStory()` 中清空 `#ending`，并删除 `play()` 中往 `#narration` 拼接原始 `outcome.ending_key` 的 `insertAdjacentHTML` 代码。
5. 仅以追加方式在 `tests/test_play_api.py`（≥4 条）与 `tests/test_frontend.py`（≥1 条）补齐测试，验收通过后同步更新 `PLAN.md`、`docs/harness/progress.md`、`docs/harness/feature_list.json`（新增 `sc-m3-05` 按 R14 置 `blocked` 等读懂门）与 `docs/learning/read-gate-m3.md`。

---

## 三、要碰的文件

- **源码**：
  - `app/schemas/stories.py`
  - `app/services/story_store.py`
  - `app/api/stories.py`
  - `app/static/index.html`
- **测试（只追加，不删改已有断言）**：
  - `tests/test_play_api.py`
  - `tests/test_frontend.py`
- **计划与状态文档（实现与验收完成后同步）**：
  - `PLAN.md`
  - `docs/harness/progress.md`
  - `docs/harness/feature_list.json`
  - `docs/learning/read-gate-m3.md`
- **禁改清单**：
  - `app/services/play_engine.py`、`app/services/conditions.py`、`app/services/blueprint_validator.py`、`app/schemas/story_blueprint.py`
  - `app/services/narrator.py`、`app/api/narrations.py`、`app/services/story_planner.py`
  - `app/models/`、`alembic/`（本批零迁移）、`requirements.txt`、任何既有测试断言

---

## 四、验收标准

1. **全量与编译**：
   - `.venv/Scripts/python.exe -m pytest -q` ≥ `271 passed`（基线 `266`，净增 ≥5），无 failed / error；
   - `.venv/Scripts/python.exe -m compileall -q app tests` 退出码为 `0`；
   - `git diff -U0 tests/` 无既有断言删除行；`alembic check` 无新增未迁移差异（本批不动模型）。
2. **功能与契约断言（只追加）**：
   - 未完结存档（新建 `ready` 与推进 1 集后的 `in_progress`，即便初始/当前数值已落入某结局区间）请求 `GET /state` 返回 `reached_ending is None`；
   - 走完 3 集达成高结局（`e1_truth`→`e2_truth`→`e3_truth`）后，`GET /state` 返回 `reached_ending == {"ending_key": "comeback", "title": "逆风翻盘", "summary": "真相带来长期信任。", "category": "high"}`，且不含 `conditions` 与 `priority`；
   - 走另一分支达成低结局（`e1_traffic`→`e2_traffic`→`e3_traffic`）后，`GET /state` 返回对应低结局 `quit`（`黯然退网` / `low`）；
   - 已完结存档以 `GET /state?change_limit=1` 请求时（`recent_state_changes` 仅含最后一条 `story_status_changed`），`reached_ending` 仍准确返回（证明查询独立于 `change_limit` 截断窗口）；
   - `tests/test_frontend.py` 断言 `/ui` 使用 `storyState.reached_ending` 渲染独立结局区，且已移除 `insertAdjacentHTML` 拼接 `outcome.ending_key`。
3. **独立变异测试（≥3 条，验收方独立执行，必须变红并还原零残留）**：
   - 变异 A：在 `load_story_state` 中把 `reached_ending` 恒返回 `None` → 已完结结局用例变红；
   - 变异 B：在 `load_story_state` 中改为只从截断后的 `recent_changes` 查找 `ending_reached`（或去掉 `event_type == ENDING_REACHED` 过滤）→ `change_limit=1` 用例或未完结用例变红；
   - 变异 C：在 `app/static/index.html` 中把结局展示改回 `insertAdjacentHTML` 拼接 `outcome.ending_key` → `tests/test_frontend.py` 新增用例变红；
   - 还原后 `grep MUTATION` 零残留且全量测试复跑通过。
4. **禁改与流程**：
   - 禁改清单 `git diff --stat` 为空；
   - 按 R14 将新功能 `sc-m3-05` 在 `docs/harness/feature_list.json` 记为 `blocked`（等待负责人完成 `docs/learning/read-gate-m3.md` 第 5 批读懂门），并按 R18 在交付时输出「三问自检」。
