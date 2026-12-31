# 首页继续游玩主入口交付报告

## 结论

PASS。首页在已有进行中存档时于 Hero 后首屏区域展示继续游玩卡片，没有进行中存档时整块入口不渲染。点击或 Enter 始终调用该存档的 `public_id`，打开期间按钮显示“正在读取…”并禁用重复触发。

## 评分与流程

- 任务评分 5/10（范围 1、契约 0、逻辑 1、验证 2、风险 1）→ L1
- 按任务书在 `frontend/dev` 工位完成，未改 API、store、后端、数据库或依赖。
- 额外注意到当日 quota guard 存在暂停文件。本批按负责人已派发的前端 P0 继续执行，未启动其他任务线。

## 改动文件

- `frontend/src/components/CreateView.vue`
  - 从 live `store.stories` 选择首个 `in_progress` 存档。
  - 新增标题、题材、集数进度和继续按钮。
  - 复用 `store.openStory(public_id)`，并用独立打开态与现有 `busy` 防止重复操作。
- `frontend/src/styles.css`
  - 新增继续卡片桌面布局及 480px 以内单列、满宽按钮规则。
- `frontend/tests/continue-latest.test.mjs`
  - 覆盖进行中条件、标题/题材/进度、精确 public_id、点击/Enter、重复操作禁用、移动端样式契约。

## 验证证据

- `frontend/../m4-dev-typecheck-continue-latest.log`：`npm run typecheck`，退出码 0。
- `frontend/../m4-dev-build-continue-latest.log`：`npm run build`，退出码 0。
- `frontend/../m4-dev-frontend-tests-continue-latest.log`：`node --test tests/*.test.mjs`，9 passed，退出码 0。

## 自查清单

- [x] 用户在首页看到进行中存档卡片，点击后进入原存档。
- [x] 本轮无新增 HTTP 端点，沿用现有 `openStory` 契约。
- [x] 正常路径有 `continue-latest.test.mjs`、typecheck、build 证据。
- [x] 失败/边界路径覆盖无 `in_progress` 时 `v-if` 不渲染及重复打开禁用。
- [x] 全量前端静态测试 9 passed。
- [x] 禁改文件未改动。
- [x] 未修改既有测试预期结果。
- [x] 未改依赖。
- [x] 未涉及缓存幂等、事务、迁移。

## 残余风险

- StorySummary 当前只提供总集数和状态，卡片显示“进行中 · N 集短剧”，无法在首页显示当前第几集。打开存档后由现有播放页展示精确回合进度。
- 本轮未启动 ego-browser 真实视口验收，390px 防横向溢出由 CSS 规则与静态测试覆盖。
