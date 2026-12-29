# SceneChoice frontend progress (方案 A)

本目录只记录前端/dev 的交付边界，不替代仓库级 harness 文档。P0 本批完成了去策划词剧透、第一幕开场引子、旁白分段演播节拍，以及首页精选剧目免等待开演入口。

验证：`npm run typecheck`、`npm run build`、全量 `pytest -q`（451 passed, 3 warnings）、`python -m compileall -q app tests scripts` 与 `python scripts/harness_gc.py --check-links --check-features` 均已执行；前端安全禁用词扫描保持 0 命中。

待验收：由 frontend/review 独立检查 390px 手机宽度、开场引子与选项衔接、旁白节拍在 reduced-motion 下的可读性，以及预置接口 404 时首页静默降级。
