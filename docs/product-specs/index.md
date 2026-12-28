# Product Specs

Index of product specs. High-level product sense is in `../PRODUCT_SENSE.md`; roadmap in `../PLANS.md`.

| Spec | Status |
|---|---|
| [new-user-onboarding.md](new-user-onboarding.md) | Not applicable — no onboarding until there is a UI (M6) |

## Current spec surface (M3)

用户能调的东西（截至 M3 代码完成）：

| 能力 | 入口 |
|---|---|
| 预览蓝图（不落库） | `POST /api/story-plans/preview` |
| 生成并落库存档 | `POST /api/stories` |
| 存档列表 / 详情 | `GET /api/stories`、`GET /api/stories/{public_id}` |
| 玩法状态（含最近旁白） | `GET /api/stories/{public_id}/state` |
| 推进一回合（规则算数，单事务） | `POST /api/stories/{public_id}/play` |
| 旁白（回合锚点缓存，生成一次） | `GET /api/stories/{public_id}/narrations/{sequence}` |
| 最小可点前端 | `GET /ui`（`/` 302 跳转） |

Specs for later milestones (novel-style input UX, auth, rate limits) should be added here when those milestones begin, not before.
