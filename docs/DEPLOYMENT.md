# SceneChoice 公网部署

这份指南用一个 Docker 容器把 API、旧版 `/ui` 和构建后的 `/app` 一起部署。仓库里的 [`Dockerfile`](../Dockerfile) 已包含前端构建、数据库迁移和健康检查。

## 5 分钟步骤

1. 在 Render、Railway 或自有云服务器创建一个 Docker 服务，部署当前仓库。Render 可以直接使用 [`render.yaml`](../render.yaml)；自有服务器可执行 `docker build -t scenechoice .`，再用 `docker run -p 8000:8000 ... scenechoice` 启动。
2. 配置必填环境变量：
   - `SCENECHOICE_DEEPSEEK_API_KEY`：服务端默认模型 Key。也可以让调用方使用 `X-DeepSeek-API-Key`，但不要把 Key 写进前端代码、URL、日志或截图。
   - `SCENECHOICE_DATABASE_URL=sqlite:////var/data/scenechoice.db`：把 SQLite 放在持久化卷中。
   - `SCENECHOICE_CORS_ORIGINS=https://你的前端域名`：逗号分隔的精确白名单，不要填 `*`。
   - 反向代理部署时设置 `SCENECHOICE_TRUST_PROXY_HEADERS=true`；直连服务保持 `false`，避免伪造 `X-Forwarded-For` 绕过限流。
3. 打开 `https://你的域名/health`，确认返回健康状态，再访问 `/app/`。Render 的健康检查路径已经在 [`render.yaml`](../render.yaml) 中设为 `/health`。
4. 第一次上线后，用一条真实但不含密钥的请求确认 CORS、限流响应和旁白接口错误响应都带有可读的 HTTP 状态。

Railway 的做法相同：选择 Dockerfile 构建，添加持久化 Volume 并挂载到 `/var/data`，再填写上述环境变量。自有云服务器还需要在 Nginx/Caddy 中转发到容器的 `8000` 端口，并让代理覆盖而不是拼接 `X-Forwarded-For`。

## 持久化和备份

SQLite 的数据库文件必须位于持久化卷。备份时同时处理 `scenechoice.db`、`scenechoice.db-wal` 和 `scenechoice.db-shm`；应用正在运行时优先使用 SQLite 的一致性备份方式或短暂停机后再复制文件，避免只复制主文件而漏掉 WAL 中尚未合并的数据。定期下载一份备份并在临时实例恢复验证。

容器本身是可替换的，`/app` 下的代码和前端构建产物不是数据备份位置。迁移由 [`Dockerfile`](../Dockerfile) 启动命令执行，数据库卷应保留在容器重建之外。

## 公网安全检查清单

- `SCENECHOICE_CORS_ORIGINS` 只列出实际前端来源，留空可以关闭 CORS；不支持通配符。
- `SCENECHOICE_TRUST_PROXY_HEADERS=true` 只用于可信反向代理之后。代理必须覆盖客户端地址头。
- 默认滑动窗口限流按进程内客户端 IP 生效；检查 `SCENECHOICE_RATE_LIMIT_ENABLED`、窗口秒数和三个接口额度是否符合部署规模。多实例部署时需要在网关或共享限流层再加一层保护。
- BYOK 请求头只在当前请求使用。任何日志、错误正文、监控标签和浏览器存储都不得记录 `X-DeepSeek-API-Key`。
- 不要把 `SCENECHOICE_DEEPSEEK_API_KEY` 提交到仓库。Render 配置中使用 `sync: false`，Railway 和自有云使用平台 Secret。
- SQLite 适合小规模单实例或低并发服务；需要多实例写入时，先迁移到受支持的外部数据库再扩容。
