# SceneChoice frontend progress (方案 A)

本目录只记录前端/dev 的交付边界，不替代仓库级 harness 文档。P0 本批完成了去策划词剧透、第一幕开场引子、旁白分段演播节拍，以及首页精选剧目免等待开演入口。

验证：`npm run typecheck`、`npm run build`、全量 `pytest -q`（451 passed, 3 warnings）、`python -m compileall -q app tests scripts` 与 `python scripts/harness_gc.py --check-links --check-features` 均已执行；前端安全禁用词扫描保持 0 命中。

待验收：由 frontend/review 独立检查 390px 手机宽度、开场引子与选项衔接、旁白节拍在 reduced-motion 下的可读性，以及预置接口 404 时首页静默降级。

## 拼图 3：自带 DeepSeek Key 与限流引导（2026-12-29）

- 新增 session/local 双模式 Key 存储、极简设置弹层与顶栏入口；仅模型生成请求携带自定义请求头。
- 429/42901 与 50301 提供温和中文提示，50301 错误可直接打开 Key 设置；预置剧与规则推进继续保持无 Key 路径。
- 待验收：前端 review 重点检查受限浏览器存储、Key 请求头最小暴露面与 390px 顶栏布局。

## 方案 1：全路径体检台与隐藏结局路线（2026-12-29）

- 新增 `POST /api/story-plans/check` 的前端类型与确定性请求封装，剧本抽屉可运行全路径体检并展示完整性、死路、不可达结局和指标覆盖区间。
- 新增蓝图 JSON 体检弹层，前端先做 JSON 对象校验后再请求，支持 Esc、遮罩关闭和滚动锁定。
- 通关结局页新增按需缓存的隐藏结局最短路线，展示命中率与样本路径，并可从第 2 集分叉重玩。未完结时体检区不输出结局标题和选择样本。
- 实测：`npm run typecheck`、`npm run build`、`python -m pytest -q`（491 passed, 3 warnings）均通过。

## 方案 1 增量：存档级体检接口（2026-12-29）

- 抽屉与通关页改用 `GET /api/stories/{public_id}/check`，首页外部 JSON 体检继续使用 `POST /api/story-plans/check`。
- 存档切换和结局切换会清空路线缓存，体检 GET 请求不携带模型密钥请求头。

## 方向 2 + 3：剧场氛围与路线图导出（2026-12-29）

- 新增纯 SVG 角色头像徽章、预置剧海报氛围回落和默认静音的原生 Web Audio 短音效，选择、换幕和结局时按用户开关播放。
- 体检结果新增 SVG 分支路线图，未完结抽屉使用防剧透占位，首页蓝图体检展示完整路线信息。
- 剧本抽屉新增服务端 JSON 导出，接口 404 时回落到当前公开蓝图下载。
- 实测：`npm run typecheck`、`npm run build`、`python -m pytest -q`（492 passed, 3 warnings）与 `python -m compileall -q app tests scripts` 均通过。

## 演出感升级：幕卡、对白气泡与抉择张力（2026-12-29）

- 新增集数转场幕卡，支持点击跳过、自动收场、故事切换清理和 reduced-motion 适配，并扩展低音电影提示音。
- 旁白按公开角色名识别对白，匹配时渲染角色头像气泡，其他文本继续使用原有安全引号高亮。
- 选项区增加 15 秒纯视觉倒计时丝线，超时只提示「对方正在等你回答」，不会自动选择。
- 实测：`npm run typecheck`、`npm run build`、`python -m pytest -q`（493 passed, 3 warnings）与 `python -m compileall -q app tests scripts` 均通过。

## 方向 2 + 3 增量：证物袋与死路修复（2026-12-29）

- 新增向后兼容的 `collected_clues` / `clue_progress` 类型、证物袋抽屉分区、获得线索 Toast 和结局页线索回收进度。
- SVG 路线图的不可达结局与死路节点可点击定位 JSON 片段，并展示中文修复提示。
- 新增 `blueprintRepair`，仅修复请求携带用户 Key，404 时温和降级提示，成功后自动回填 JSON、重跑体检并展示前后统计。
- 实测：`npm run typecheck`、`npm run build`、`python -m pytest -q`（497 passed, 3 warnings）与 `python -m compileall -q app tests scripts` 均通过。

## 前端打磨：分享链接与 URL 直达（2026-12-29）

- 新增分享 URL 工具，支持 `?story=` 和 `?preset=` 生成、读取、清理与剪贴板温和降级。
- 应用启动可直达存档或预置剧，成功进入游玩页同步 `?story=`，返回列表或无效参数会清理 URL。
- 结局卡、剧本抽屉和预置剧海报卡新增复制分享链接反馈，预置卡改为非按钮容器避免嵌套按钮。
- 实测：`npm run typecheck`、`npm run build`、`python -m pytest -q`（498 passed, 3 warnings）与 `python -m compileall -q app tests scripts` 均通过。

## O1：剧场首页主推轮播与筛选（2026-12-29）

- 首页新增暗夜主推剧 Hero 轮播，支持循环切换、圆点指示、立即开演与复制分享链接。
- 剧场区新增关键词搜索，覆盖精选剧目与最近存档，并提供全部、进行中、已通关状态筛选。
- 新增 O1 静态护栏测试，延续前端安全禁用词零命中约束。
- 已验证：`npm run typecheck` 与 `npm run build` 通过。全量测试与 compileall 待本次交付收尾执行。

## O2：键盘快捷键与演播节奏（2026-12-29）

- 播放页支持数字键 1/2/3 选择、B 键开关剧本抽屉、空格或 Enter 跳过幕卡，并过滤输入控件焦点。
- 新增标准、快进、瞬显三档演播节奏，持久化到 `sc-pace`，旁白节拍使用对应 CSS 延迟。
- 已追加 O2 静态护栏测试。

## O3：灵感模板与体检台工具栏（2026-12-29）

- 创作区新增四枚灵感模板胶囊，点击只填入灵感并聚焦输入框，不自动开拍。
- 蓝图体检台新增 JSON 格式化、清空和从当前存档导入工具。
- 已追加 O3 静态护栏测试。

## O4：结局战绩分享与剧场成就统计（2026-12-29）

- 结局页新增朋友圈战绩文案生成与安全复制提示。
- 首页最近存档区新增已开演与已通关成就统计胶囊。
- 已追加 O4 静态护栏测试。

## O5：前情提要与伏笔回收海报（2026-12-29）

- 游玩页新增默认折叠的前情提要时间线，按集数与故事切换自动收起。
- 结局海报补充伏笔回收数量，保持底栏安全区布局。
- 已追加 O5 静态护栏测试。

## O6：剧目星标收藏与快捷键速查（2026-12-29）

- 预置剧与最近存档支持本地星标收藏，首页新增收藏筛选胶囊并保持非嵌套按钮结构。
- 剧本抽屉底部新增键盘快捷键速查微提示。
- 已追加 O6 静态护栏测试。

## O7：本地 JSON 导入与剧情笔记（2026-12-29）

- 蓝图体检台支持 512KB 以内的本地 `.json` 文件导入，并在读取异常时温和提示。
- 剧本抽屉支持复制仅含公开人物信息与本局选择编年史的 Markdown 剧情笔记。
- 已追加 O7 静态护栏测试。

## O8：旁白呼吸骨架与同题材再拍（2026-12-29）

- 旁白生成等待态升级为暗夜呼吸骨架卡，并适配 reduced-motion。
- 结局页新增同题材再拍入口，通过一次性草稿回填首页创作区。
- 已追加 O8 静态护栏测试。

## O9：SSE 流式旁白与打字微光（2026-12-29）

- 新增 SSE 旁白接收器，支持增量回调、AbortSignal 及 404/405 或非流式响应自动回退。
- 播放页实时展示流式旁白和末尾呼吸光标，兼容 reduced-motion。
- 已追加 O9 静态护栏测试。

## O10：全面屏安全区与回到顶部（2026-12-29）

- 补齐页面、抽屉与弹窗的底部安全区，并统一交互元素 focus-visible 焦点环。
- 游玩页新增超过 320px 滚动后显示的回到顶部轻浮钮，尊重 reduced-motion。
- 已追加 O10 静态护栏测试。

## P3 剧情档案馆评分记录（2026-12-31）

- 评分 10/10（范围2、契约1、逻辑2、验证2、风险1；同类返工/漏测+2）→ L3；模型/流程：Codex medium/high，完整 dev→review→verify；返工：继承 P2 导航回归校准；漏测：390px 真实浏览器证据受环境缺少 Playwright 限制；耗时：本批约 40 分钟；结论：dev 提交 d72c7c7，review PASS，verify PASS（typecheck/build/4 tests/2 mutations），已与 origin/master 解决冲突并通过全量 527 passed，待 PR #33 合并。

## P3 390px 浏览器补验（2026-12-31）

- 评分 4/10（范围1、契约0、逻辑0、验证2、风险1）→ L1；模型/流程：Codex low，verify-only；返工：无；漏测：Playwright 包不可用，改用 ego-browser；耗时：约 10 分钟；结论：PASS，基线 `origin/master@a0d2eb4`，390×844 启动页/主菜单/空存档继续/新游戏首页无横向溢出，reduced-motion 和焦点通过，页面事件为空；typecheck/build/4 个 Node 测试/527 个 Python 测试全绿。
