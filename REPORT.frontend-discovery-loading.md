# Discover / Saves 加载体验报告

## 结论

PASS。Discover 精选剧目和 Saves 存档现在各自显示接近内容卡片的加载骨架，失败时提供可聚焦的重试按钮，空数组时提供进入 Create 的下一步操作。

## 改动

- `frontend/src/components/CreateView.vue`
  - 增加精选剧目与存档骨架，带 `aria-busy` 和独立中文标签。
  - 增加精选剧目重试、存档重试与列表失败跟踪。
  - 空状态按钮只滚动并聚焦灵感输入框，不会提交故事。
- `frontend/src/styles.css`
  - 增加骨架卡片、shimmer 动画、窄屏布局和 reduced-motion 降级。
- `frontend/tests/discovery-loading.test.mjs`
  - 覆盖骨架、失败重试、空状态下一步和重复提交保护契约。

## 验证

- `cd frontend && npm run typecheck` → PASS
- `cd frontend && npm run build` → PASS
- `node --test frontend/tests/*.test.mjs` → **8 passed**
- `git diff --check` → PASS

## 边界与残余风险

- 未改 API、store、后端、数据库或依赖。frontend/dev 既有未提交差异保持原样，未纳入本批提交。
- 本批未做真实 390px ego-browser 操作验收，移动端只由现有 CSS 契约与构建验证覆盖。
- 存档接口失败状态由 CreateView 观察现有 `loadingList` 与 `error` 变化推断，store 契约未扩展。
