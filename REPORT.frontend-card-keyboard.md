# REPORT — 内容卡片键盘激活与事件隔离

## 结果

完成 `TASK.frontend-card-keyboard.md`。精选剧目卡片与存档卡片现在支持 Enter/Space 激活，收藏、开演、分享等卡片内按钮在键盘事件上停止冒泡，鼠标点击继续使用既有 `.stop` 隔离。卡片补充 `aria-disabled` 与 `:focus-visible` 焦点样式，移动端布局规则未改变。

## 改动文件

- `frontend/src/components/CreateView.vue`
  - 两类卡片增加 Enter/Space 键盘激活。
  - 存档卡片补充 `aria-disabled`。
  - 四个嵌套按钮增加 `@keydown.stop`，保留既有点击动作。
- `frontend/src/styles.css`
  - 增加卡片键盘焦点可视轮廓。
- `frontend/tests/discover-saves-scope.test.mjs`
  - 增加 Enter/Space、嵌套按钮冒泡隔离、焦点语义回归断言。

## 验证证据

- `cd frontend && npm run typecheck` → PASS（退出码 0）
- `cd frontend && npm run build` → PASS（退出码 0）
- `cd frontend && node --test tests/*.test.mjs` → PASS（7 passed, 0 failed）
- `git diff --check` → PASS

## 残余风险

- 未做真实模型调用或后端改动。
- 本批未重复启动浏览器，390px 无横向溢出继续由现有 `overflow-x: clip` 与移动端内容轨道规则保障，之前的独立 verify 已实测该视口。

PIPELINE_STATUS: PASS
