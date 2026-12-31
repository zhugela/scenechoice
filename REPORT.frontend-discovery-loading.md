# Discover / Saves 加载体验报告

## 结论

PASS。Discover 精选剧目和 Saves 存档现在各自显示接近内容卡片的加载骨架，失败时提供可聚焦的重试按钮，空数组时提供进入 Create 的下一步操作。

## 改动

- `frontend/src/components/CreateView.vue`
  - 增加精选剧目与存档骨架，带 `aria-busy` 和独立中文标签。
  - 增加精选剧目重试、存档重试，并消费独立的 Saves 列表失败状态。
  - 空状态按钮只滚动并聚焦灵感输入框，不会提交故事。
- `frontend/src/stores/story.ts`
  - 为 `loadStories` 增加 `listLoadFailed`、`listLoadError`、显式 ownership token 和 request sequence。请求开始清零，成功保持清零，失败置为真并保留既有列表。
  - 非列表动作统一转移列表错误 ownership。成功重试只清理仍由列表请求拥有的 shared error，即使其它错误使用相同文案也会保留。旧并发请求不能覆盖新请求的列表、loading 或失败状态。
- `frontend/src/styles.css`
  - 增加骨架卡片、shimmer 动画、窄屏布局和 reduced-motion 降级。
- `frontend/tests/discovery-loading.test.mjs`
  - 覆盖骨架、失败重试、空状态下一步和重复提交保护契约。

## 验证

- `cd frontend && npm run typecheck` → PASS
- `cd frontend && npm run build` → PASS
- `node --test frontend/tests/*.test.mjs` → **8 passed**
- 回归覆盖非空旧列表 reload 失败时保留旧列表且仍显示重试状态，以及空列表失败。
- 回归覆盖旧并发响应隔离、重试成功清理列表错误、独立错误保留、同文案冲突与重试不重复创建。
- `git diff --check` → PASS

## 边界与残余风险

- 未改 API、后端、数据库或依赖。仅在 store 增加 Saves 列表请求状态；frontend/dev 既有未提交差异保持原样，未纳入本批提交。
- 本批未做真实 390px ego-browser 操作验收，移动端只由现有 CSS 契约与构建验证覆盖。
- Saves 失败状态现在由 store 的 `listLoadFailed` 显式维护，CreateView 不再依赖共享 `error` 或 `stories.length` 推断。列表请求采用 generation 守卫，组件卸载后没有本地异步回调写入。
