# Saves 最近更新排序交付报告

## 结果

PASS。Saves 与首页继续游玩入口现在共用 `updated_at` 降序排序。所有时间都缺失或非法时保留 API 返回顺序，避免客户端猜测顺序。存档卡与继续游玩卡显示可读的最近更新时间，未知时间显示明确的兜底文案。

## 改动文件

- `frontend/src/types.ts`
  - `StorySummary.updated_at` 接入现有后端字段，并允许旧 fixture 缺失或为 `null`。
- `frontend/src/components/CreateView.vue`
  - 新增安全时间解析、全量合法才排序的稳定降序排序和中文更新时间文案。
  - Saves 列表与首屏继续游玩入口均消费排序后的集合。
  - 保留搜索、状态筛选、收藏、点击和键盘行为。
- `frontend/src/styles.css`
  - 为继续游玩卡与存档卡的更新时间增加窄屏安全样式。
- `frontend/tests/continue-latest.test.mjs`
  - 更新既有继续游玩契约，确认入口从排序集合选取进行中存档。
- `frontend/tests/saves-recency.test.mjs`
  - 覆盖字段、降序排序、非法/缺失回退、继续游玩目标、更新时间文案与样式契约。

## 验证证据

- `m4-dev-typecheck-saves-recency.log`：`npm run typecheck`，退出码 0。
- `m4-dev-build-saves-recency.log`：`npm run build`，退出码 0。
- `m4-dev-frontend-tests-saves-recency.log`：`node --test tests/*.test.mjs`，10 passed，退出码 0。
- `git diff --check -- frontend/src/types.ts frontend/src/components/CreateView.vue frontend/src/styles.css frontend/tests/continue-latest.test.mjs`：本批已跟踪改动无空白错误。

## 边界与残余风险

- 未修改后端 API、store、数据库、依赖或 `frontend/dist`。
- frontend/dev 原有未提交差异保持原样，未清理、未纳入本批提交。
- 时间显示使用浏览器 `Intl.DateTimeFormat("zh-CN")`，具体时区和本地化标点由用户浏览器环境决定。
- 本批未进行真实浏览器截图验收，390px 由现有布局规则与静态前端测试覆盖。
