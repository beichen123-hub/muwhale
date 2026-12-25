<p align="center">
  <img src="docs/logo.png" alt="幕鲸 MuWhale" width="112" />
</p>

<h1 align="center">幕鲸 · MuWhale</h1>

<p align="center">
  <strong>让每一部好片，游进你的私人影院。</strong><br />
  开源轻量级网盘影院海报墙、自动追剧与内置 302 播放中心（原名「云幕 CineFlow」，完全兼容旧版数据与 STRM 文件）。<br />
  一站式完成 <strong>网盘资源检索（PanSou）→ 自动转存与追剧 → 多账号 STRM 定时同步 → 内置 302 直连 / 原画中转 → Emby 自动刷新刮削 → 实时入库通知</strong>。
</p>

[![License: MIT](https://img.shields.io/badge/License-MIT-cyan.svg)](LICENSE)
[![Quark Drive](https://img.shields.io/badge/%E5%A4%B8%E5%85%8B%E7%BD%91%E7%9B%98-%E6%B5%B7%E6%8A%A5%E5%A2%99%20%2B%20302-4f46e5.svg)](#核心特性)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Vue 3](https://img.shields.io/badge/Vue-3.5-emerald.svg)](https://vuejs.org/)

---

## v2.2.2 修复部分播放器遇 HLS (`m3u8`) 反复重试无法播放

默认仅对确实需要重写分片绝对地址的 **Hills / Yamby** 补全 HLS 播放列表，其他客户端（`其他`、浏览器、Infuse、VidHub、Kodi、Filmly 等）默认走 **`HLS 直接 302`**，让播放器直接收到以 `.m3u8` 结尾的重定向地址，避免在 `.mp4` 路径上直接返回 `200` 列表文本导致反复重试失败。同时修复「跟随默认」空规则判断，并补充 `Filmly / Kodi / AfuseKt` 客户端识别。详见 [v2.2.2 更新说明](docs/release-v2.2.2.md)。

## v2.2.1 上线全新「幕鲸 MuWhale」品牌 Logo

正式启用青 → 靛蓝 → 紫罗兰配色的「叠卡 M + 播放键」透明底品牌 Logo，同步更新浏览器 Favicon、登录页、顶部导航栏与 README 封面。详见 [v2.2.1 更新说明](docs/release-v2.2.1.md)。

## v2.2.0 正式更名为「幕鲸 MuWhale」

启用全新独立品牌名 **幕鲸 MuWhale**（「让每一部好片，游进你的私人影院。」），告别同名项目混淆。**完全兼容旧版 `./data`、`./strm` 及已有 Emby / 飞牛影视媒体库，无需重扫。** 新仓库与镜像地址：`beichen123-hub/muwhale` / `ghcr.io/beichen123-hub/muwhale:latest`。

详见 [v2.2.0 更新说明](docs/release-v2.2.0.md)。

## v2.1.1 修复部分 4K 视频播放无声与飞牛 NAS 升级说明

修复了夸克 `fmp4_av` 接口对部分 4K HEVC MP4 返回纯视频无声轨的问题：当同一画质同时包含 `normal_video_info.url`（完整音视频）与 `video_info.url`（可能为纯视频轨）时，优先选取通过域名安全校验的 `normal_video_info.url`。同时补充了飞牛 NAS（fnOS）免编译 Compose 部署、一键升级方法以及 `.strm` 外挂字幕插件避坑提示。

详见 [v2.1.1 更新说明](docs/release-v2.1.1.md)。

## v2.1.0 MKV 播放兼容、高帧率识别与账号校验

遇到 Yamby 等客户端误用杜比视界解码器时，可在「播放 → 302 播放策略」启用智能回落，单独为该客户端选择「MKV 杜比标记兼容」。默认关闭。命中 H.264 与杜比视界 Profile 8 标记冲突的文件会通过 NAS 中转，不重新编码。

搜索和文件预览会标出名称中的帧率及插帧提示。一键选优和追剧自动搜索会优先考虑解码负担更低的版本。已绑定的链接继续优先使用，手动选择不受影响。

播放账号统一处理原始加号和百分号编码。进入「播放 → 存储管理」点击「检测」，可以分别查看网页端 Cookie 和移动端取链结果。新账号还没有视频索引时，请先同步一个视频目录再检测。

详见 [v2.1.0 更新说明](docs/release-v2.1.0.md)。

## v2.0 重大更新

- **内置 SmartStrm 风格「302 播放中心」**：全新左侧栏工作台（`任务管理` / `存储管理` / `存储浏览` / `302 播放策略` / `播放日志`），可独立替代外部 STRM/302 工具（仍保留可选 SmartStrm Webhook 备用）。
- **多账号夸克 Cookie + 移动端参数**：支持主账号与多个独立播放账号（如「夸克主」「夸克二」，上限 20）；支持自定义改名、目录浏览、有效性实时检测徽章、从 Quark302 `settings.json` / `cURL` 智能粘贴提取与参数完整性校验。
- **零抓包原画回落（已修复大文件 4K 限制）**：不填移动端参数时，网关默认「智能回落」自动使用夸克桌面端 `User-Agent` 拉取原画下载流中转播放（避免普通浏览器 UA 触发 `code 23018` 大文件限制）；补填移动参数后无缝切换纯 302 直连，无需重扫 STRM。
- **STRM 定时任务 & 一键「运行所有」**：按账号和目录配置每天定时同步时间，支持立即运行、一键运行所有、查看结果、编辑、删除（删除任务保留已生成 STRM 与网盘文件）。
- **职责清晰的「设置」页 & Emby 官方 API 自动刷新**：
  - 独立配置接口（`/api/quark302/playback-config` 与 `/api/quark302/integration-config`），播放策略与存储/联动配置互不覆盖；
  - 直观的 **三段路径映射图**（宿主机 `STRM_HOST_DIR` → 幕鲸容器 `/app/strm` → Emby 容器内路径）；
  - STRM 新增或更新后 8 秒防抖调用 Emby 官方 `POST /Library/Refresh` 全库扫描 API（先校验 `/Library/PhysicalPaths` 与 API Key 权限，无变动不重复刷库）。
- **实时 `[q302]` 容器可观测日志**：每次 `redirect`（302）、`playlist`（HLS）、`proxy` / `proxy_done`（精确转发字节数）、`sync` 和 `error` 实时输出到容器 stdout（绝不记录 Cookie、签名 URL 或密钥）。
- **免 Root 主力手机抓包指南**：新增 [docs/quark-mobile-capture.md](docs/quark-mobile-capture.md)，提供 iOS 免越狱 / 电脑安卓模拟器 / 参数复用等实用方案。
- **13 大榜单 + 2000–2026 年份筛选**：首页新增 `国外电影` 榜单，全部榜单支持按 `2000–2026` 逐年筛选与按年份排序。

---

## 界面预览

### 首页影院焦点轮播 & 热门海报墙
![首页海报墙](docs/screenshots/home.png)

### 剧集详情页（豆瓣 + 烂番茄 + IMDb + TMDB 四方评分）
![剧集详情与评分](docs/screenshots/detail.png)

### 内置 302 播放中心 — 任务管理（SmartStrm 风格工作台）
![302 播放中心任务管理](docs/screenshots/playback-tasks.png)

### 多账号夸克存储管理（Cookie + 移动端参数 + 实时检测）
![多账号存储管理](docs/screenshots/playback-accounts.png)

### 302 播放策略与客户端分流规则
![302 播放策略](docs/screenshots/playback-policy.png)

### 内置「夸克移动端参数获取指南」独立页面（一键跳转 & 复制过滤域名）
![移动端参数获取指南](docs/screenshots/mobile-guide.png)

### 一站式后台设置（唯一主存储 / 三段路径映射 / Emby 自动刷新）
![后台设置](docs/screenshots/settings.png)

### 手机端深度适配（3 列海报墙 + 悬浮玻璃底栏 + 底部抽屉弹窗）
<p align="center">
  <img src="docs/screenshots/mobile.png" alt="手机端适配" width="320" />
</p>

---

## 工作链路

```text
豆瓣 / TMDB 热门海报墙（2000-2026 年份筛选 + 四方评分）
   ├── 点击「下载」→ PanSou 搜夸克资源 → 预览选集 / 一键选优 → 转存至唯一主存储账号
   └── 点击「订阅」→ Cron 定时搜新集 → 增量转存缺失集数（自动过滤广告文件）
                         │
                         ├──→ 实时推送入库通知（Telegram / 企业微信 / Bark / Webhook）
                         ├──→ 自动派发 STRM 同步 → 写入共享目录（STRM_HOST_DIR ↔ /app/strm ↔ Emby）
                         └──→ 8 秒防抖调用 Emby 官方 API 刷新媒体库（POST /Library/Refresh）
                                       │
                                       ▼
                     播放器连 302 代理端口（默认 8099）
                       ├── 已配移动端参数 → HTTP 302 直连夸克 CDN（不占上行带宽）
                       └── 仅填网页 Cookie → 智能回落原画中转（零抓包，适合局域网）
```

---

## 核心特性

- **夸克网盘专属海报墙 & 13 大榜单**
  - 内置豆瓣实时热榜、近期热剧、国产新剧、美剧、韩剧、日剧、动漫、综艺、院线热映、热门电影、国外电影、TMDB 热播、TMDB 连载；全部榜单支持 **2000–2026 逐年筛选** 与年份排序。
  - 详情页聚合 **豆瓣评分 + 烂番茄新鲜度 + IMDb 评分 + TMDB 评分**、高清剧照、简介与演职员。
- **全自动追剧订阅调度**
  - 优先追踪已绑定分享链接，失效或无更新时回退 PanSou 重搜，按 `S01E0X / EP / 第X集` 智能识别并仅增量转存缺失集数；自动过滤推广/说明文件。
- **内置 302 播放中心（SmartStrm 风格工作台）**
  - **任务管理**：表格展示 `任务名 | 存储 | 路径 | 定时 | 下次运行 | 操作`，支持 **`运行所有`**、**添加任务**、单任务运行/编辑/详情/删除；
  - **存储管理**：支持主存储账号（可自定义重命名）+ 最多 20 个独立夸克 Cookie + 移动端参数账号，实时显示检测结果与 `401` 失效提示；
  - **存储浏览**：在线浏览真实网盘目录，或搜索已索引视频并执行取链测试 / 导出 M3U；
  - **302 播放策略**：Emby（`8099`）/ 飞牛影视（`8100` 试验端口）入口一键复制，卡片式播放模式（`智能回落` / `仅直连` / `仅原画中转`），画质档位、HLS 分片补全与客户端分流规则矩阵；
  - **播放日志**：页面筛选查看 + 容器 stdout `[q302]` 实时结构化日志（含 `proxy_done` 精确字节数）。
- **入库通知与消息推送（4 大渠道）**
  - 支持 **Telegram Bot**、**企业微信群机器人**、**Bark (iOS)**、**自定义 Webhook (POST JSON)**，覆盖手动转存、追剧新增与异常告警，后台一键测试。
- **账号密码保护 & 手机端深度适配**
  - 全站 API 登录鉴权（后台随时改密）；手机端悬浮底栏与底部抽屉弹窗。
- **可选：夸克 TV 扫码模式（实验性）**
  - 可配合独立 OpenList v4.2.10 容器启用扫码授权（详见 [docs/quark-tv.md](docs/quark-tv.md)）。因受夸克官方设备数量限制且返回 `.m3u8` HLS 转码流，**日常主力推荐使用 Cookie + 移动端参数模式**。

---

## 依赖说明

| 组件 | 是否必需 | 说明 |
| :--- | :---: | :--- |
| **PanSou（盘搜）** | **必需** | 搜索夸克资源需配置可用的 [fish2018/pansou](https://github.com/fish2018/pansou) API 地址 |
| **夸克网盘 Cookie** | **必需** | 用于主账号转存、追剧及播放取链；播放端可额外添加多个独立 Cookie 账号 |
| **夸克移动端参数** | **可选** | 取链成功后可使用 302 直连或 HLS 列表。智能回落会在取链失败时使用服务器中转。[获取指引](docs/quark-mobile-capture.md) |
| **Emby API Key** | **可选** | 填上可实现新增/变更 STRM 后自动通知 Emby 扫描媒体库（官方 `POST /Library/Refresh`） |
| **SmartStrm** | **不需要** | 已内置 302 播放中心与 STRM 同步引擎；关闭内置网关时仍可保留原 SmartStrm Webhook 联动 |
| **TMDB API Key** | **可选** | 填上可开启 TMDB 榜单、高清横幅和 TMDB 评分 |

---

## 多种部署方式

幕鲸采用 **Python FastAPI + Vue 3 + SQLite** 架构，无外置数据库依赖，支持多种部署方式。

### 方式一：Docker Compose 部署（NAS / Linux 推荐）

适用于 **飞牛 fnOS、群晖、极空间、威联通、绿联 NAS** 及任意 Docker 主机：

```bash
git clone https://github.com/beichen123-hub/muwhale.git
cd muwhale
cp .env.example .env   # 可按需修改 STRM_HOST_DIR（须同时挂载到 Emby）
docker compose up -d --build
```

- **管理页面**：`http://<设备IP>:8090`
- **Emby 302 代理入口**：`http://<设备IP>:8099`
- **飞牛影视试验代理入口**：`http://<设备IP>:8100`

> 如需与 Emby 联动，请确保 `STRM_HOST_DIR` 对应的宿主机目录也挂载到了 Emby 容器（例如 Emby 挂载 `/media/MuWhale-STRM`，老用户继续保留原目录即可），并在幕鲸 **「设置 → 2. STRM 自动生成与 Emby 刷新联动」** 中填写 Emby 容器内路径。  
> 仓库已配置 GitHub Actions 自动构建 `amd64 / arm64` 镜像到 GHCR，也可将 `image:` 设为 `ghcr.io/beichen123-hub/muwhale:latest` 直接拉取运行。

### 方式一（推荐）：飞牛 NAS（fnOS）免编译部署与升级

无需克隆源码或在 NAS 上编译，直接在飞牛 **Docker → Compose → 新增项目** 粘贴下面配置即可：

```yaml
services:
  muwhale:
    image: ghcr.io/beichen123-hub/muwhale:latest
    container_name: muwhale
    restart: unless-stopped
    ports:
      - "8090:8090"
      - "8099:8099"
      - "8100:8100"
    volumes:
      - ./data:/app/data
      - /vol1/1000/media/CineFlow-STRM:/app/strm  # 改成你的 STRM 宿主机真实目录，并同步挂给 Emby
    environment:
      - TZ=Asia/Shanghai
      - DATA_DIR=/app/data
      - Q302_BIND=0.0.0.0
      - Q302_STRM_DIR=/app/strm
      - STRM_HOST_DIR=/vol1/1000/media/CineFlow-STRM
```

> **飞牛影视授权提示**：如果要让飞牛影视读取生成的 `.strm`，请先在 **系统设置 → 应用 → 影视 → 可访问文件** 中将 `CineFlow-STRM` 单独添加为只读授权目录，再在飞牛影视里添加媒体库。

**日常升级方法（保留 `./data` 与 `./strm`，不会丢数据，无需重扫 STRM）：**

- **GHCR 镜像部署（推荐）**：
  - 图形界面：打开飞牛 **Docker → Compose**，找到项目点击 **「更新 / 拉取最新镜像并重建容器」**；
  - SSH 命令行（进入 `docker-compose.yml` 所在目录）：
    ```bash
    docker compose pull && docker compose up -d
    ```
    若固定了版本标签（如 `:2.1.0`），将标签改为新版本号（如 `:2.1.1`）后执行上述命令。
- **源码 `build: .` 部署**：
  ```bash
  git pull
  docker compose up -d --build
  ```
- 升级前建议先备份 `./data`；升级后在浏览器按 **`Ctrl+F5`** 强刷，播放器退出旧页面重新点开影片即可获取新直链。

> **Emby 外挂字幕插件提示**：`.strm` 文件仅含播放地址文本，无法计算视频哈希。若剧集文件为短集号命名（如 `01.mp4.strm`），请**关闭 `MeiamSub.Thunder` 等插件的自动下载字幕**，否则插件会拿裸集号盲搜并批量下错无关字幕、拖慢扫库。

---

### 方式二：Docker 单条命令部署

```bash
docker build -t muwhale:latest .
docker run -d \
  --name muwhale \
  --restart unless-stopped \
  -p 8090:8090 \
  -p 8099:8099 \
  -p 8100:8100 \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/strm:/app/strm \
  -e TZ=Asia/Shanghai \
  -e DATA_DIR=/app/data \
  -e Q302_BIND=0.0.0.0 \
  -e Q302_STRM_DIR=/app/strm \
  -e STRM_HOST_DIR=$(pwd)/strm \
  muwhale:latest
```

---

### 方式三：Linux 原生部署（systemd 常驻，无需 Docker）

环境要求：**Python 3.11+**、**Node.js 20+**（仅构建前端时需要）：

```bash
git clone https://github.com/beichen123-hub/muwhale.git /opt/muwhale
cd /opt/muwhale

cd frontend && npm ci && npm run build && cd ..
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt

DATA_DIR=/opt/muwhale/data Q302_STRM_DIR=/opt/muwhale/strm .venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8090
```

确认可访问后写入 `/etc/systemd/system/muwhale.service` 并 `sudo systemctl enable --now muwhale` 守护运行。

---

### 方式四：Windows 本机运行（无需 Docker）

```powershell
git clone https://github.com/beichen123-hub/muwhale.git
cd muwhale

cd frontend
npm ci
npm run build
cd ..

python -m venv .venv
.\.venv\Scripts\pip install -r backend\requirements.txt
.\.venv\Scripts\uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8090
```

---

### 方式五：开发者前后端分离模式

```bash
# 终端 1：后端
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8090 --reload

# 终端 2：前端
cd frontend && npm ci && npm run dev
```

---

## 首次使用配置指南

1. **登录与改密**：首次启动默认账号 `admin` / 密码 `admin123`（可通过 `ADMIN_USER` / `ADMIN_PASS` 环境变量自定义），登录后请立即在 **「设置 → 6. 登录账号密码设置」** 修改密码。
2. **设置 → 1. 存储账号**：填入唯一主夸克账号 Cookie，点击 **「检测 Cookie 与容量」**，配置默认分类目录。
3. **设置 → 3. PanSou 搜索服务**：填入 PanSou API 地址并测试连通性。
4. **播放 → 302 播放策略**：开启内置 302 播放网关，填写 Emby 真实后端地址（如 `http://192.168.1.10:8096`）和写入 STRM 的播放入口（如 `http://192.168.1.10:8099`），选择播放模式（推荐 `智能回落`）。
5. **播放 → 存储管理**：主账号可自定义重命名并补充移动端参数；如需多个夸克账号，点 **「+ 添加夸克账号」**（参数获取见 [docs/quark-mobile-capture.md](docs/quark-mobile-capture.md)）。
6. **播放 → 任务管理**：点击 **「+ 添加任务」**，选择账号和网盘目录、设置每日定时时间与 STRM 输出相对目录，保存后即同步生成 `.strm`。
7. **设置 → 2. STRM 自动生成与 Emby 刷新联动**：核对三段路径映射，填入 Emby 容器内 STRM 根路径和 Emby 控制台创建的专用 API Key，勾选自动扫描，点击 **「检测 API Key 与路径匹配」**。
8. **Emby 客户端**：将 Emby 客户端服务器地址指向 **`http://<设备IP>:8099`**（而非真实 `8096`），即可获得 302 跳转、策略控制和实时 `[q302]` 日志统计。

---

## 环境变量说明

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `DATA_DIR` | `./data` | SQLite 数据库、`quark302` 索引与签名密钥目录 |
| `Q302_BIND` | `127.0.0.1` | 302 代理监听地址（Docker Compose 默认设为 `0.0.0.0`） |
| `Q302_STRM_DIR` | `<DATA_DIR>/strm` | 幕鲸容器内 STRM 实际输出目录 |
| `STRM_HOST_DIR` | `./strm` | 宿主机共享 STRM 目录（供设置页三段路径映射展示与 Compose 挂载） |
| `MUWHALE_EMBY_PORT` | `8099` | Emby 302 代理宿主机端口（Compose，兼容旧变量 `CINEFLOW_EMBY_PORT`） |
| `MUWHALE_FNTV_PORT` | `8100` | 飞牛影视试验代理宿主机端口（Compose，兼容旧变量 `CINEFLOW_FNTV_PORT`） |
| `ADMIN_USER` / `ADMIN_PASS` | `admin` / `admin123` | 首次初始化管理员账号密码 |
| `HTTP_PROXY` / `HTTPS_PROXY` | 空 | 可选代理（用于 Telegram 通知、TMDB、烂番茄、IMDb） |
| `NO_PROXY` | 空 | 建议将内网 IP、夸克、豆瓣域名加入直连名单 |

---

## 本地测试

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
cd frontend && npm ci && npm run build
```

## 开发者与致谢

- **开发者**：Kris X

### 参考与集成项目

- **[Cp0204/SmartStrm](https://github.com/Cp0204/SmartStrm)** — 302 播放中心交互设计、STRM 定时任务工作流、Webhook 联动思路以及夸克移动端参数方案参考
- **[fish2018/pansou](https://github.com/fish2018/pansou)** — 夸克网盘资源聚合检索 API 服务
- **[OpenListTeam/OpenList](https://github.com/OpenListTeam/OpenList)** — 可选的夸克 TV 扫码授权隔离组件
- **媒体服务与评分数据**：[Emby](https://emby.media/)、[TMDB](https://www.themoviedb.org/)、豆瓣、[OMDb](https://www.omdbapi.com/)（IMDb / 烂番茄评分）

## 技术栈

- **后端**：Python 3.11 · FastAPI · aiohttp · SQLite · APScheduler · HTTPX
- **前端**：Vue 3 · Vite · TailwindCSS · Lucide Icons

## 安全与免责声明

- 切勿公开暴露管理后台或将 `.env`、`.env.tv`、Cookie、移动端参数、Emby API Key、数据库与签名密钥提交到 GitHub。
- 本项目仅供个人学习、影视元数据整理与家庭媒体库自动化管理研究使用，请严格遵守当地法律法规及云盘服务商条款。

## License

[MIT](LICENSE)
