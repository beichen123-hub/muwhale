# 云幕 · CineFlow

> **专为夸克网盘资源打造的轻量级影院海报墙与全自动追剧系统**  
> 告别臃肿的 PT 下载器与繁琐插件，专注 **夸克网盘影视资源检索（PanSou）→ 内置夸克一键/定时转存 → 实时入库消息通知 → 可选 SmartStrm 302 秒播**。

[![License: MIT](https://img.shields.io/badge/License-MIT-cyan.svg)](LICENSE)
[![Quark Drive](https://img.shields.io/badge/%E5%A4%B8%E5%85%8B%E7%BD%91%E7%9B%98-%E4%B8%93%E5%B1%9E%E6%B5%B7%E6%8A%A5%E5%A2%99-4f46e5.svg)](#核心特性)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Vue 3](https://img.shields.io/badge/Vue-3.5-emerald.svg)](https://vuejs.org/)

---

## 界面预览

### 首页影院焦点轮播 & 热门海报墙
![首页海报墙](docs/screenshots/home.png)

### 剧集详情页（豆瓣 + 烂番茄 + IMDb + TMDB 四方评分）
![剧集详情与评分](docs/screenshots/detail.png)

### 一站式后台设置（夸克网盘 / PanSou / SmartStrm 302 / 入库通知）
![后台设置](docs/screenshots/settings.png)

### 手机端深度适配（3 列海报墙 + 悬浮玻璃底栏 + 底部抽屉弹窗）
<p align="center">
  <img src="docs/screenshots/mobile.png" alt="手机端适配" width="320" />
</p>

---

## 为什么做「云幕 · CineFlow」？

很多影音玩家已经不玩 PT 了，日常追剧全靠**夸克网盘**，但传统工具（如 MoviePilot）偏重 PT 站点保号、做种和下载器配置，体积庞大、门槛偏高。

**云幕 · CineFlow** 专为**夸克网盘党**设计，把整条链路精简到一个轻量单容器中：

```text
豆瓣/TMDB 热门海报墙（发现想看的剧）
   ├── 点击「下载」→ 调用 PanSou 搜夸克资源 → 预览选集/改目录或一键选优 → 自动转存到你的夸克网盘
   └── 点击「订阅」→ 按 Cron 定时自动搜夸克新集 → 增量转存缺失集数（自动过滤广告文件）
                         │
                         ├──→ 实时推送入库通知（Telegram / 企业微信 / Bark / Webhook）
                         └──→ 可选触发 SmartStrm Webhook → 秒级生成 .strm → Emby / Jellyfin 302 直链播放
```

---

## 核心特性

- **夸克网盘资源专属海报墙**
  - 原生内置夸克网盘客户端能力：后台直接配置夸克 Cookie、一键检测登录态与剩余容量、按 **电视剧 / 电影 / 动漫 / 综艺** 自动规划目录结构（如 `/电视剧/剧名 (年份)/Season 1`），支持手动预览分享目录勾选集数、自动过滤 `.txt`/推广图等广告文件。
- **12 大实时影视榜单 + 四方权威评分**
  - 内置豆瓣实时热榜、近期热剧、国产新剧、美剧、韩剧、日剧、动漫、综艺、院线热映、热门电影、TMDB 热播、TMDB 连载，严格 24 条整行对齐。
  - 点击任意剧集弹出详情页，聚合展示 **豆瓣评分（含评价人数）+ 烂番茄新鲜度 + IMDb 评分 + TMDB 评分**、高清剧照、剧情简介与演职员。
- **全自动追剧订阅调度**
  - 支持按 Cron 定时检查更新：优先追踪已绑定的持续更新夸克链接，失效或无更新时自动回退 PanSou 重搜夸克新链，按 `S01E0X / EP / 第X集` 智能识别并**仅增量转存缺失集数**；内置原子事务与唯一约束，杜绝重复订阅和重复调度。
- **实时入库通知推送（4 大渠道）**
  - 详见下方 [入库通知与消息推送](#入库通知与消息推送) 章节。
- **可选联动 SmartStrm（夸克 302 秒播）**
  - 转存完成后秒级回调 [SmartStrm](https://github.com/Cp0204/SmartStrm) Webhook，精准局部扫描对应目录生成 `.strm`，配合 Emby / Jellyfin / 飞牛影视实现不占本地硬盘的 302 直链秒播。
- **账号密码保护 & 手机端深度适配**
  - 全站 API 登录鉴权（后台随时改密）；手机端自动切换悬浮玻璃底栏与底部抽屉式弹窗。

---

## 入库通知与消息推送

每次夸克资源入库或追剧遇到异常，云幕都会第一时间通过你配置的渠道推送消息：

### 触发场景
- **手动转存 / 一键自动选优成功**：通知影片名称、转存集数/文件数、夸克目标目录以及 SmartStrm 触发状态；
- **订阅自动追更发现新集并入库**：推送新增集数（例如 `E05, E06`）、夸克目录与入库状态；
- **异常告警（可选开关）**：PanSou 搜索失败、夸克 Cookie 过期或转存异常时及时提醒。

### 推送内容示例
```text
追剧更新入库: 人生切割术
影视: 人生切割术
新增: E07, E08 (2 个文件)
目录: /电视剧/人生切割术 (2022)/Season 2
SmartStrm: 已触发 SmartStrm (tv) -> /电视剧/人生切割术 (2022)/Season 2
```

### 支持的通知渠道（后台可视化配置 + 一键发送测试）
| 渠道 | 所需配置 | 说明 |
| :--- | :--- | :--- |
| **Telegram Bot** | `Bot Token` + `Chat ID` | 支持自定义反代 API 地址或走环境变量代理 |
| **企业微信群机器人** | `Webhook URL` | 自动以 Markdown 卡片格式推送到微信/企业微信 |
| **Bark (iOS)** | `https://api.day.app/<DeviceKey>` | 支持自建 Bark 服务端，iPhone 实时弹窗提醒 |
| **自定义 Webhook** | 任意接收 `POST JSON` 的接口 | 发送 `{"title", "content", "level"}`，可自由对接飞书、钉钉、Gotify、ntfy 等 |

---

## 依赖说明（先看这一段）

| 组件 | 是否必需 | 说明 |
| :--- | :---: | :--- |
| **PanSou（盘搜）** | **必需** | 云幕本身不内置爬虫，搜索夸克资源需配置一个可用的 [fish2018/pansou](https://github.com/fish2018/pansou) API 地址（自建或可用公网实例均可） |
| **夸克网盘 Cookie** | **必需** | 用于后台校验容量、预览分享和自动转存文件 |
| **quark-auto-save (QAS)** | **不需要** | 云幕已内置夸克转存和定时追更引擎，无需额外安装 QAS |
| **SmartStrm** | **可选** | 装了可自动生成 `.strm` 给 Emby/Jellyfin 302 播放；**不装完全不影响云幕搜片、夸克转存、自动追剧和入库通知**，直接用夸克 App / Infuse / VidHub / 飞牛影视直连网盘即可观看 |
| **TMDB API Key** | **可选** | 填上可开启 TMDB 榜单、高清横幅和 TMDB 评分；不填也可正常使用豆瓣全部榜单、烂番茄与 IMDb 评分 |

---

## 多种部署方式

云幕采用 **Python FastAPI + Vue 3 单端口托管 + SQLite** 架构，无外置数据库依赖，不局限于 NAS 或 Docker，几乎可以在任何设备上运行。

### 方式一：Docker Compose 部署（NAS / Linux / 通用推荐）

适用于 **飞牛 fnOS、群晖、极空间、威联通、绿联 NAS** 以及任意安装了 Docker 的 Linux / macOS / Windows 主机：

```bash
git clone https://github.com/beichen123-hub/cineflow.git
cd cineflow
docker compose up -d --build
```

启动后浏览器访问：`http://<设备IP>:8090`

> 仓库已配置 GitHub Actions 自动构建 `amd64 / arm64` 镜像到 GHCR，也可以直接将 `docker-compose.yml` 中的 `image:` 设为 `ghcr.io/beichen123-hub/cineflow:latest`（注释掉 `build: .`）免编译直接拉取运行。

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

适用于 **Ubuntu / Debian / CentOS / 树莓派 / 轻量云服务器**，环境要求 **Python 3.10+** 与 **Node.js 18+**（仅编译前端时需要 Node）：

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
Description=CineFlow Quark Cloud Poster Wall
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
git clone https://github.com/beichen123-hub/cineflow.git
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
   - 若使用 SmartStrm 做夸克 302 播放，开启联动并填入 Webhook 地址（`http://<SmartStrm_IP>:8024/webhook/<Token>`）与对应任务名，点击 **「测试 Webhook」**。
5. **配置入库通知 & TMDB（可选）**
   - 按需开启 Telegram / 企业微信 / Bark / 自定义 Webhook，点 **「发送测试通知」** 验证；
   - 如需开启 TMDB 榜单与高清横幅，填入免费的 TMDB API Key（国内网络环境可在设置或容器环境变量中配置代理）。

---

## 环境变量说明

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `DATA_DIR` | `./data` | SQLite 数据库与升级备份存放目录 |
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
