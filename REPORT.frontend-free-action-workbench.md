# 自由行动工作台收口报告

## 结果

PASS（dev 自测）。在既有 `frontend/dev` 未提交差异上收口四种自由行动模式、服务端旁白契约、草稿清理和切档竞态保护。没有清理或重写其它工作区差异。

## 本批改动

- `frontend/src/components/PlayerView.vue`
  - 提供“做什么 / 说什么 / 故事 / 观察”四种模式。
  - 500 字符上限、Ctrl/Cmd + Enter 提交、提交中与播放/旁白生成期间禁用重复提交。
  - 草稿按 `public_id` 隔离保存，切档恢复，成功后清理，失败时显示可见状态。
- `frontend/src/stores/story.ts`
  - 自由行动请求绑定 `viewSeq`，刷新状态结果必须匹配当前存档。
  - 成功同步旁白进度，失败记录 action 以支持现有重试入口。
  - 本地 1–500 字符校验。
- `frontend/src/api.ts`
  - 增加 `POST /api/stories/{public_id}/actions` 封装。
- `app/api/narrations.py`
  - 增加四模式请求模型、空白文本拒绝和服务端长度校验。
- `app/prompts/narration.py`、`app/services/narrator.py`
  - 将自由行动类型和原文注入旁白上下文，观察模式增加环境细节约束，并以 action sequence 作为旁白缓存锚点。
- `tests/test_narrations.py`、`frontend/tests/free-action.test.mjs`
  - 覆盖四模式持久化与 prompt、非法输入无写入、未开始回合错误、前端草稿/防重入/切档静态契约。

## 第 1 次修复轮

- `app/api/narrations.py` 在写入前拒绝不支持的蓝图版本，并把 `BlueprintVersionError` 映射为既有 `409/40902` 契约。
- 自由行动事件先 `flush` 再生成旁白，生成失败或版本错误统一回滚，避免遗留 `player_action`。
- `PlayerView.vue` 为自由行动请求加入 generation 与 `public_id` 守卫。切档或卸载后，旧 Promise 不会清空新存档的草稿、输入或状态。
- 新增旧版本预检与 narrator 版本异常回滚测试，以及前端身份守卫静态断言。

## 验证

- `cd frontend && npm run typecheck` → PASS
- `cd frontend && npm run build` → PASS
- `cd frontend && node --test tests/*.test.mjs` → **5 passed**
- `python -m pytest -q tests/test_narrations.py` → **67 passed, 2 warnings**
- 第 1 次修复轮回归：旧蓝图版本 `409/40902` 且无遗留 `player_action`，旁白版本异常回滚，均 PASS
- `python -m compileall -q app tests scripts` → PASS
- 全量 `python -m pytest -q` → **498 passed, 19 failed, 3 warnings**。19 个失败均为既有 `tests/test_m4_release_prep.py` 旧工位契约与 `frontend/src/styles.css` 中 `.archive-secret` 禁用词扫描、O 系列历史契约缺失，未由本批文件引入。完整输出见本次命令终端记录。

## 残余风险与取舍

- 当前 API 要求存档先完成一次普通选择，才允许提交自由行动。首回合自由行动需要扩展 `play_engine` / episode 状态契约，本批按任务边界未扩展。
- 任务书未列 `app/services/narrator.py`，但现有自由行动 API/prompt 依赖其 `NarrationContext` 与缓存锚点字段。本批保留并提交该必要差异，供 review 明确边界。
- 1440 / 1024 / 390 真实 ego-browser 视口证据由 review/verify 工位补做。
