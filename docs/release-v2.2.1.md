# 幕鲸 MuWhale v2.2.1

> 让每一部好片，游进你的私人影院。

## 全新品牌 Logo 正式上线

- 新增 **青 → 靛蓝 → 紫罗兰** 渐变透明底「叠卡 M + 播放键」官方 Logo（深度契合深空午夜蓝海报墙视觉风格）。
- 同步接入：
  - 浏览器标签页图标（`frontend/public/favicon.png`）
  - 顶部玻璃导航栏与登录卡片（`frontend/public/logo.png`）
  - GitHub 仓库 `README.md` 居中封面（`docs/logo.png`）
- 无后端接口或数据库变更，完全兼容 `v2.2.0` 及更早版本的 `./data` 与 `.strm` 数据。

## 升级方式

- **GHCR 镜像部署（飞牛 NAS 推荐）**：
  ```bash
  docker compose pull && docker compose up -d
  ```
- **源码构建部署**：
  ```bash
  git pull
  docker compose up -d --build
  ```

升级后请按 `Ctrl+F5` 强制刷新浏览器查看全新 Logo 与 Favicon。
