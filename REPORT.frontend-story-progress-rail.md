# 故事页非剧透进度摘要报告

结论：PASS

改动：桌面故事信息栏增加当前集数、状态文案和安全的线索 collected/total 摘要。非法或缺失 clue_progress 回退到已收集数量，不展示线索标题、隐藏结局、秘密或原始指标增量。

证据：
- `frontend/npm run typecheck` → PASS
- `frontend/npm run build` → PASS
- `cd frontend && node --test tests/*.test.mjs` → 14 passed

残余风险：未采集真实 1440px、1024px、390px 浏览器截图，交由 control 后续 review/verify。既有 dirty 差异未清理、未纳入本批提交。
