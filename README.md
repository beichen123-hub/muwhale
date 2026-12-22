# 云幕 · CineFlow

> 轻量、清爽的私人云端影院海报墙与自动追剧系统 —— 告别臃肿的 PT 下载器，专注 **豆瓣/TMDB 发现 + PanSou 搜夸克 + 内置夸克转存 + 可选 SmartStrm 302 秒播**。

[![License: MIT](https://img.shields.io/badge/License-MIT-cyan.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Vue 3](https://img.shields.io/badge/Vue-3.5-emerald.svg)](https://vuejs.org/)

---

## 核心特性

- **影院级暗色海报墙（PC + 手机深度适配）**
  - 首页焦点轮播大图 + 12 大实时榜单：豆瓣实时热榜、近期热剧、国产新剧、美剧、韩剧、日剧、动漫、综艺、院线热映、热门电影、TMDB 热播、TMDB 连载。
  - 手机端悬浮玻璃底栏 + 底部抽屉式弹窗，单手刷剧体验顺滑。
- **剧集详情页 & 四方权威评分**
  - 点击任意海报即看高清剧照、剧情简介、演职员、集数进度，聚合展示 **豆瓣评分 + 烂番茄新鲜度 + IMDb 评分 + TMDB 评分**。
- **一键搜夸克 + 内置夸克网盘转存**
  - 联动 [PanSou](https://github.com/fish2018/pansou) 聚合检索夸克资源，支持展开预览分享目录、按需勾选集数、自由修改保存目录，也支持 **「自动选最优」** 一键转存，自动过滤广告推广文件。
- **定时追剧自动增量转存**
  - 支持按 Cron 周期自动检查更新：优先追踪已绑定的长期更新链接，失效或无更新时自动调用 PanSou 重搜，仅增量转存缺失集数，自动避免重复订阅与重复调度。
- **可选联动 SmartStrm（302 直链秒播）**
  - 转存完成后自动触发 [SmartStrm](https://github.com/Cp0204/SmartStrm) Webhook，秒级生成 `.strm` 文件推送至 Emby / Jellyfin / 飞牛影视实现不占本地硬盘的 302 播放。
- **多渠道消息通知 + 账号密码保护**
  - 内置 **Telegram / 企业微信机器人 / Bark / 自定义 Webhook** 推送；全站接口登录鉴权，后台随时修改账号密码。

---

## 依赖说明（先看这一段）

| 组件 | 是否必需 | 说明 |
| :--- | :---: | :--- |
| **PanSou（盘搜）** | **必需** | 云幕本身不内置爬虫，搜索夸克资源需配置一个可用的 [fish2018/pansou](https://github.com/fish2018/pansou) API 地址（自建或可用公网实例均可） |
| **夸克网盘 Cookie** | **必需** | 用于在后台校验容量、预览分享和转存文件 |
| **quark-auto-save (QAS)** | **不需要** | 云幕已内置夸克转存和追更引擎，无需额外安装 QAS |
| **SmartStrm** | **可选** | 装了可自动生成 `.strm` 给 Emby/Jellyfin 302 播放；**不装完全不影响云幕搜片、转存和自动追剧**，直接用夸克 App / Infuse / VidHub / 飞牛影视直连网盘即可观看 |
| **TMDB API Key** | **可选** | 填上可开启 TMDB 榜单、高清横幅和 TMDB 评分；不填也可正常使用豆瓣全部榜单、烂番茄与 IMDb 评分 |

---

## 多种部署方式

云幕采用 **Python FastAPI + Vue 3 静态产物单端口托管 + SQLite** 架构，无外置数据库依赖，几乎可以在任何设备上运行。

### 方式一：Docker Compose 部署（NAS / Linux / 通用推荐）

适用于 **飞牛 fnOS、群晖、极空间、威联通、绿联 NAS** 以及任意安装了 Docker 的 Linux / macOS / Windows 主机：

```bash
git clone https://github.com/beichen123-hub/cineflow.git cineflow
cd cineflow
docker compose up -d --build
```

启动后浏览器访问：`http://<设备IP>:8090`

> 如果仓库已启用 GitHub Actions 发布到 GHCR，也可以直接把 `docker-compose.yml` 里的 `build: .` 注释掉，将 `image:` 改为 `ghcr.io/beichen123-hub/cineflow:latest`，无需本地编译直接拉取运行。

---

### 方式二：Docker 单条命令部署

```bash
docker build -t cineflow:latest .
docker run -d \
  --name cineflow \
  --restart unless-stopped \
  -p 8090:8090 \
  -v $(pwd)/data:/app/data \
  -e TZ=Asia/Shanghai \
  -e DATA_DIR=/app/data \
  cineflow:latest
```

---

### 方式三：Linux 服务器原生部署（无需 Docker，systemd 守护常驻）

适用于 **Ubuntu / Debian / CentOS / 树莓派 / 轻量云服务器**，环境要求 **Python 3.10+** 与 **Node.js 18+**（仅构建前端时需要 Node）：

```bash
# 1. 拉取代码
git clone https://github.com/beichen123-hub/cineflow.git /opt/cineflow
cd /opt/cineflow

# 2. 编译前端静态页面
cd frontend
npm install
npm run build
cd ..

# 3. 创建 Python 虚拟环境并安装后端依赖
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt

# 4. 前台试运行（确认能访问 http://<IP>:8090）
DATA_DIR=/opt/cineflow/data .venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8090
```

确认无误后配置 `systemd` 开机自启（`/etc/systemd/system/cineflow.service`）：

```ini
[Unit]
Description=CineFlow Cloud Media Poster Wall
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/cineflow
Environment="DATA_DIR=/opt/cineflow/data"
Environment="TZ=Asia/Shanghai"
ExecStart=/opt/cineflow/.venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8090
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

启用并启动服务：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cineflow
sudo systemctl status cineflow
```

---

### 方式四：Windows 本机直接运行（无需 Docker）

环境要求：**Python 3.10+**、**Node.js 18+**（打开 PowerShell 执行）：

```powershell
git clone https://github.com/beichen123-hub/cineflow.git cineflow
cd cineflow

# 1. 编译前端
cd frontend
npm install
npm run build
cd ..

# 2. 安装后端依赖并启动
python -m venv .venv
.\.venv\Scripts\pip install -r backend\requirements.txt
.\.venv\Scripts\uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8090
```

启动后浏览器打开：`http://127.0.0.1:8090`

---

### 方式五：macOS / 开发者前后端分离模式

适合想二次开发或自定义 UI 的朋友：

```bash
# 终端 1：启动 FastAPI 后端（热重载）
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8090 --reload

# 终端 2：启动 Vite 前端开发服务器（自动代理 /api 到 8090）
cd frontend
npm install
npm run dev
```

开发模式访问：`http://localhost:5173`

---

## 反向代理示例（外网访问）

- **Lucky（推荐）**：在「Web 服务」规则下新增反向代理子规则，前端填你的域名，后端填 `http://<内网IP>:8090`。
- **Nginx**：
  ```nginx
  server {
      listen 80;
      server_name ys.example.com;

      location / {
          proxy_pass http://127.0.0.1:8090;
          proxy_set_header Host $host;
          proxy_set_header X-Real-IP $remote_addr;
          proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
          proxy_set_header X-Forwarded-Proto $scheme;
      }
  }
  ```
- **Caddy**：
  ```caddyfile
  ys.example.com {
      reverse_proxy 127.0.0.1:8090
  }
  ```

---

## 首次使用配置指南

1. **登录系统**
   - 首次启动默认账号：`admin`，默认密码：`admin123`（可通过环境变量 `ADMIN_USER` / `ADMIN_PASS` 在首次初始化前自定义）。
   - 登录后请第一时间前往 **「设置」→「登录账号密码设置」** 修改密码。
2. **配置夸克网盘**
   - 浏览器登录 [pan.quark.cn](https://pan.quark.cn/)，按 `F12` 打开网络面板，复制任意请求头里的完整 `Cookie`，粘贴到后台设置并点击 **「检测 Cookie 与容量」**。
   - 按习惯设置电视剧 / 电影 / 动漫 / 综艺默认根目录（如 `/电视剧`、`/电影`）。
3. **配置 PanSou**
   - 填写你的 PanSou 地址（如 `http://192.168.1.10:8888`）及 Token（如有），点击 **「测试连通性」**。
4. **配置 SmartStrm（可选）**
   - 若使用 SmartStrm 做 302 播放，开启联动并填入 Webhook 地址（`http://<SmartStrm_IP>:8024/webhook/<Token>`）与对应任务名，点击 **「测试 Webhook」**。
5. **配置消息通知 & TMDB（可选）**
   - 按需开启 Telegram / 企业微信 / Bark / 自定义 Webhook，点 **「发送测试通知」** 验证；
   - 如需开启 TMDB 榜单与高清横幅，填入免费的 TMDB API Key（国内网络环境可在设置或容器环境变量中配置代理）。

---

## 环境变量说明

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `DATA_DIR` | `./data` | SQLite 数据库与备份存放目录 |
| `ADMIN_USER` | `admin` | 首次初始化数据库时的管理员用户名 |
| `ADMIN_PASS` | `admin123` | 首次初始化数据库时的管理员密码 |
| `HTTP_PROXY` / `HTTPS_PROXY` | 空 | 可选代理（用于 Telegram 通知、TMDB、烂番茄、IMDb） |
| `NO_PROXY` | 空 | 建议将内网 IP、夸克、豆瓣域名加入直连名单 |

---

## 技术栈

- **后端**：Python 3.11 · FastAPI · SQLite · APScheduler · HTTPX
- **前端**：Vue 3 · Vite · TailwindCSS · Lucide Icons

## 免责声明

本项目仅供个人学习、影视元数据整理与家庭媒体库自动化管理研究使用。请严格遵守当地法律法规与各云盘服务商的使用条款，切勿用于任何违法或侵权用途。

## License

[MIT](LICENSE)
