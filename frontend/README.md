# SceneChoice 手机竖屏前端（`/app`）

基于 Vue 3 + TypeScript + Vite + Pinia 构建的移动端竖屏阅读体验（目标视口 390×844），与 M3 零构建单页版 `/ui` 共存。

## 开发启动

先启动 FastAPI 后端（默认 `http://127.0.0.1:8000`），再启动 Vite 开发服务器：

```powershell
cd frontend
npm install
npm run dev
```

开发服务器默认监听 `http://127.0.0.1:5173/app/`，自动将 `/api` 与 `/health` 代理到 `http://127.0.0.1:8000`。

## 类型检查与构建

```powershell
cd frontend
npm run typecheck
npm run build
```

- 构建基础路径：`base: "/app/"`
- 构建产物目录：`frontend/dist/`（已加入 `.gitignore`，不入仓）
- 入口文件 `frontend/dist/index.html` 中的静态资源均引用 `/app/assets/...`

## FastAPI `/app` 挂载与 `/ui` 共存

- 后端在 `app/main.py` 中挂载 `frontend/dist` 到 `/app`：
  - `GET /app` 与 `GET /app/` 返回构建后的 `frontend/dist/index.html`
  - `GET /app/assets/*` 返回对应静态资源，并拒绝目录穿越请求
- 若本地尚未执行 `npm run build`（即 `frontend/dist` 缺失），后端仍可正常启动：
  - 访问 `/app` / `/app/` 返回受控 `503` 提示（指引执行 `npm run build` 或访问 `/ui`）
  - 既有旧版 `/ui`、`GET /`（跳转 `/ui`）、`GET /health` 与所有 `/api/*` 接口均不受影响
