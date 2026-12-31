# P3 390px 浏览器补验任务书

评分 4/10（范围1 契约0 逻辑0 验证2 风险1）→ 档位 L1 → Codex low，verify-only，复用现有 verify 工位，不改业务代码。

目标
补齐已合并前端在 390×844 竖屏下的真实浏览器回归证据。

可改文件边界
仅允许新增 verify 报告、任务书和进度记录，不改 `frontend/src/**`、后端或依赖。

验收标准
- 启动页、主菜单、无存档继续提示、新游戏首页可依次到达。
- 390×844 下 `document` 与 `body` 均无横向溢出。
- reduced-motion 生效，启动按钮可获得焦点。
- 页面事件无浏览器错误。
- typecheck、build、前端 Node 测试和全量 pytest 全绿。

参考文件路径
`frontend/PROGRESS.md`
`frontend/tests/release-loop.test.mjs`
`docs/harness/progress.md`
