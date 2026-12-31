# 前端导航活动态交付报告

## 评分与范围

- 任务评分 5/10（范围 1、契约 0、逻辑 1、验证 2、风险 1），按任务书执行。
- 仅修改 `frontend/src/App.vue`、`frontend/src/styles.css`、`frontend/tests/nav-active-state.test.mjs` 与本报告。
- 未改 API、store、后端、数据库、依赖，也未清理 frontend/dev 的旧未提交差异。

## 实现

- 以 `HOME_NAV_ITEMS` 统一渲染 Home、Discover、Saves、Create，活动按钮绑定 `active` 与 `aria-current="page"`，并设置 `aria-controls`。
- 点击或键盘激活按钮会立即更新活动态，再使用 `scrollIntoView({ behavior: "smooth" })` 定位到对应区段。
- 滚动监听通过 `requestAnimationFrame` 节流，IntersectionObserver 作为增强路径同步区段，缺少 Observer 时继续使用滚动监听安全降级。
- 组件销毁或离开首页时断开 Observer、移除滚动监听并取消未执行的帧回调。
- 活动样式移除“首个按钮永远高亮”的旧规则，区段增加滚动顶部间距，保留 `overflow-x: clip` 的移动端横向溢出保护。

## 验证证据

- `npm run typecheck` → exit 0
- `npm run build` → exit 0，Vite 产物生成于 `frontend/dist`
- `node --test tests/*.test.mjs` → **6 passed, 0 failed**，含新增 `nav-active-state.test.mjs`
- 完整命令输出已写入临时日志目录 `m4-dev/.nav-check-logs/`，聊天仅保留摘要。
- 新增契约测试覆盖活动态、`aria-current`、平滑定位、滚动同步、Observer 可用性判断、降级路径、卸载清理、键盘按钮语义与移动端溢出规则。

## 自查清单

- [x] 用户在首页点击或滚动导航时看到当前区段高亮和可访问当前项语义。
- [x] 本轮无 HTTP 端点变更，前端只消费现有 DOM 区段。
- [x] 正常路径证据为 typecheck/build/6 项前端测试全通过。
- [x] 失败路径由 `typeof IntersectionObserver === "function"` 缺失时的滚动监听降级覆盖。
- [x] 未改禁改文件、既有测试预期或依赖。
- [x] 未涉及缓存键、事务、迁移或数据库。

## 残余风险

- 本轮未采集真实浏览器截图，390px 横向约束由现有 CSS 与静态契约测试守护，独立 verify 可再做一次无头浏览器实测。
- `IntersectionObserver` 可用时仍保留轻量滚动监听，以保证大区段在视口内持续滚动时活动态及时更新。
## Verify 修复轮 1

- 复现：390×844 点击 Discover 后，旧的 30% 视口锚点落入 Create，平滑滚动结束时活动态错误回退。
- 修复：滚动同步锚点固定在导航下方 96px，按区段顶部距锚点的最近距离选择活动项，避免短 Discover 区段被后续 Create 覆盖。
- 回归契约：`nav-active-state.test.mjs` 模拟 featured top=107、create top=210，断言最终活动项仍为 featured。
