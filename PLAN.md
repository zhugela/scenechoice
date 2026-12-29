# PLAN — M3 第 5 批 · 存档结局卡片

按[本批计划](docs/harness/plan-next.md)，玩家重新打开已完结存档时，页面从 `GET /api/stories/{public_id}/state` 读取结局，在旁白外展示标题、类别和摘要。未达成时返回 null。读取过程不写库、不调用模型。

2026-12-28 全量 266 → 271 通过，编译和 Alembic 检查通过。独立变异验收和[负责人三问](docs/learning/read-gate-m3.md)待完成，`sc-m3-05` 保持 blocked。

## M3 第 4 批 · 旁白生成迁移至 POST

执行依据见 [批次计划](docs/harness/plan-m3-batch4.md)。本批只改 HTTP 入口与页面调用，保留回合缓存和错误映射。

- 玩家在 `/ui` 选择后，页面通过 `POST /api/stories/{public_id}/narrations/{sequence}` 生成或回放旁白。刷新仍从 `/state` 读取。
- POST 和兼容 GET 的 200 响应均带 `Cache-Control: no-store`。旧 GET 已标记弃用，直接请求仍可能产生费用。
- 2026-12-28 全量测试 259 → 266 通过，编译通过。`sc-m3-04` 等待独立变异验收和负责人读懂门。

## 历史计划 — M3 第 2 批：`/state` 带上最近一回合的旁白

> 背景：旁白接口在真模型下修好之后（`cddaa2e`，200 + 283 字），前端要渲染「进度 + 旁白」得发两次请求，
> 而且第二次还得先知道回合锚点 `sequence`——客户端没这个知识。
> 基线：`cddaa2e`，`251 passed`。

## 一、现状（已核实）

| 事实 | 证据 |
|---|---|
| `/state` 已有指标、集数状态、最近流水、`last_sequence` | `app/api/stories.py:241-286`、`StoryStateData`（`app/schemas/stories.py:60-66`） |
| 旁白单独一个端点，要传 `sequence` 且会被换算成回合锚点 | `app/api/narrations.py`、`narrator.load_context` |
| 旁白已落库，`(story_id, sequence)` 唯一，一个回合只有一条 | `app/models/narration.py`、迁移 `0004` |

## 二、本批做什么（一件）

`GET /api/stories/{public_id}/state` 的响应里增加 `latest_narration`：

```
data.latest_narration = {sequence, text, model, created_at} | null
```

- 只读**已缓存**的旁白（`narrations` 里 `sequence` 最大的那条），**绝不触发模型调用**；
- 没有旁白时是 `null`（不是空对象、不是空字符串）；
- 原有字段一个不改、顺序不动（向后兼容）。

## 三、边界条件

1. 一次 `play` 之后取 `/state`：要么 `null`（还没请求过旁白），要么是上一回合那条。
   本批**不**让 `/state` 顺手生成旁白——那会让一个只读接口开始花钱。
2. 两个回合都有旁白：返回 `sequence` 大的那条。
3. 不存在的 `public_id`：仍然是 404/40401，行为不变。
4. 版本不支持 / 库外改坏：本端点不重建蓝图，行为不变。

## 四、实现落点

| 文件 | 改什么 |
|---|---|
| `app/schemas/stories.py` | 新增 `LatestNarration`；`StoryStateData` 加 `latest_narration: LatestNarration \| None = None` |
| `app/services/story_store.py` | `load_story_state` 一并查出最近一条旁白（`order_by(Narration.sequence.desc()).limit(1)`），返回三元组；时间戳走 `as_utc` |
| `app/api/stories.py` | 组装 `latest_narration` |

## 五、禁改清单

- `app/services/play_engine.py`、`app/services/blueprint_validator.py`、`app/schemas/story_blueprint.py`
- `app/services/narrator.py` 的生成与缓存逻辑（本批只读它写下的行）
- 任何已有测试的断言

## 六、验收标准

1. `pytest -q` ≥ 254（基线 251，新增 ≥3）。
2. 新增用例：
   - 没有旁白 → `latest_narration is null`；
   - 生成过旁白 → 带上该条，且 fake client 调用次数**没变**（证明没触发生成）；
   - 两个回合都有 → 取 `sequence` 大的那条。
3. 变异 ≥2 条，必须变红：
   - 去掉 `order_by(...desc())` → 「取最新」用例红；
   - 返回空对象代替 `null` / 或改成触发一次生成 → 对应用例红。
4. 真机验证：对已有旁白的故事取 `/state`，`latest_narration.sequence` 与刚才 `/narrations` 返回的锚点一致。
