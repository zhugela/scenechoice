# SceneChoice frontend progress (方案 A)

本目录只记录前端/dev 的交付边界，不替代仓库级 harness 文档。P0 本批完成了去策划词剧透、第一幕开场引子、旁白分段演播节拍，以及首页精选剧目免等待开演入口。

验证：`npm run typecheck`、`npm run build`、全量 `pytest -q`（451 passed, 3 warnings）、`python -m compileall -q app tests scripts` 与 `python scripts/harness_gc.py --check-links --check-features` 均已执行；前端安全禁用词扫描保持 0 命中。

待验收：由 frontend/review 独立检查 390px 手机宽度、开场引子与选项衔接、旁白节拍在 reduced-motion 下的可读性，以及预置接口 404 时首页静默降级。\n\n## 拼图 3：自带 DeepSeek Key 与限流引导（2026-12-29）\n\n- 新增 session/local 双模式 Key 存储、极简设置弹层与顶栏入口；仅模型生成请求携带自定义请求头。\n- 429/42901 与 50301 提供温和中文提示，50301 错误可直接打开 Key 设置；预置剧与规则推进继续保持无 Key 路径。\n- 待验收：前端 review 重点检查受限浏览器存储、Key 请求头最小暴露面与 390px 顶栏布局。\n