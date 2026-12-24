# 幕鲸 MuWhale v2.2.0

> 让每一部好片，游进你的私人影院。

## 品牌升级：云幕 CineFlow 正式更名为「幕鲸 MuWhale」

为避免与现有同名项目 `CineFlow` 混淆，本版本起项目正式启用独立品牌名称 **幕鲸（MuWhale）**：

- **新仓库地址**：`https://github.com/beichen123-hub/muwhale`（原 `cineflow` 地址由 GitHub 自动重定向）
- **新 GHCR 镜像**：`ghcr.io/beichen123-hub/muwhale:latest`（及 `:2.2.0`）
- **界面文案统一**：浏览器标题、登录页、顶部导航、302 播放中心、抓包指引及测试通知已统一为 **幕鲸 MuWhale**
- **完全向后兼容**：保留内部主账号标识 `cineflow` 与旧版环境变量兼容，**无需迁移 `./data`、无需重新生成 `.strm`、无需重配 Emby / 飞牛影视媒体库**

## 从 v2.1.x 升级

- **GHCR 镜像部署（飞牛 NAS 推荐）**：将 `docker-compose.yml` 中的 `image:` 更新为 `ghcr.io/beichen123-hub/muwhale:latest`，然后执行：
  ```bash
  docker compose pull && docker compose up -d
  ```
- **源码构建部署**：
  ```bash
  git pull
  docker compose up -d --build
  ```

保留原有 `./data` 与 `./strm` 挂载目录即可无缝升级，升级后按 `Ctrl+F5` 强制刷新浏览器。
