# Saves 排序切换交付报告

- 结论：PASS。Saves 默认按最近更新降序，支持“最近更新 / 标题”按钮切换。
- 改动：`frontend/src/components/CreateView.vue` 增加 `Intl.Collator("zh-CN", { numeric: true, sensitivity: "base" })` 标题排序，显式索引保证稳定性，筛选链路复用当前搜索、状态和收藏过滤；继续游玩入口仍使用最近更新序列。
- 样式：`frontend/src/styles.css` 增加排序控件活动态与窄屏换行规则。
- 测试：`frontend/tests/saves-sort-toggle.test.mjs` 覆盖排序契约、中文/数字标题稳定排序、筛选共存和按钮键盘可操作语义。
- 证据：`npm run typecheck` PASS；`npm run build` PASS；`node --test tests/*.test.mjs` PASS（11 tests）。
- 额外检查：`git diff --check` 仅报告任务前已有 `docs/harness/progress.md` EOF 空行警告。
- 残余风险：`powershell -File docs/harness/check.ps1` 仍被任务前既有 `frontend/src/styles.css` / `StoryDrawer.vue` 的 `.archive-secret` 命中安全扫描而失败，本批未改任务边界外文件；390px 真实浏览器验收留给 verify 工位。
