# P3 390px 浏览器补验报告

结论：PASS

基线

- `frontend/verify` 对齐 `origin/master@a0d2eb4`。
- 浏览器规则按仓库要求使用 ego-browser，未安装或引入 Playwright 包。

浏览器证据

- TaskSpace：`scenechoice 390px verify 20261231`
- 真实页面：`http://127.0.0.1:5174/app/`
- 视口：390×844，`prefers-reduced-motion: reduce`
- 启动页、主菜单、新游戏首页均为 `scrollWidth=390`、`bodyScrollWidth=390`、`overflow=false`
- 启动按钮获得焦点，active class 为 `primary start-button`
- 点击继续游戏显示“还没有可继续的存档，先开始一局新故事吧。”
- 新游戏首页存在 `home-home`、`home-create`、`home-archive`、`home-featured`
- `page.events()` 返回空数组，未发现浏览器事件错误

命令证据

- `npm run typecheck` PASS
- `npm run build` PASS
- `node --test tests/*.test.mjs` 4 passed, 0 failed
- `python -m pytest -q` 527 passed, 3 warnings

残余风险

- 本机没有 Playwright npm 包，浏览器回归使用 ego-browser 完成，未生成 Playwright trace 文件。
- 本轮未调用真实模型，API 失败状态沿用已有 Node 契约测试。
