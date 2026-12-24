# 云幕 CineFlow v2.1.1

## 修复部分 4K 视频 302 播放无声

当移动端取链请求包含 `fmp4_av` 时，夸克对部分 4K HEVC MP4（例如某些修复版 4K 剧集）会在同一画质条目下同时返回两个地址：

- `video_info.url`：可能为纯视频无声轨（仅 1 条视频流，无音轨，但接口元数据仍可能误报含 `aac` 音轨）；
- `normal_video_info.url`：完整的音视频封装流（如 `H.264 3840×2160` + `AAC 2ch 128kbps`）。

本版调整了 `select_link()` 选流逻辑：

- 保留 `fmp4_av` 兼容性，**优先选取通过域名安全校验的 `normal_video_info.url`**；
- 未返回 `normal_video_info.url`（或链接未通过安全校验）时，自动回退到 `video_info.url`。
- 新增单元测试 `test_normal_video_info_preferred`，覆盖优先选流与不安全域名回退场景。

> 说明：本修复针对夸克 302 返回纯视频轨导致的无声问题。若播放器端因网页浏览器不支持 `AC3 / DTS / TrueHD` 或音频直通配置不兼容导致无声，仍需在播放器端调整解码或直通设置。

## 文档与部署补充

- 在 `README.md` 补充 **飞牛 NAS（fnOS）** 免编译 GHCR Compose 部署示例、飞牛影视目录授权提示与一键升级步骤。
- 新增 **`.strm` 外挂字幕插件避坑提示**：`.strm` 无法计算视频哈希，短集号命名（如 `01.mp4.strm`）时请关闭 `MeiamSub.Thunder` 等插件的自动下载字幕，避免盲搜下错无关字幕并拖慢 Emby 扫库。

## 升级方式

保留原有 `./data` 与 `./strm` 目录，升级不会丢失账号、配置或密钥，也无需重扫 STRM（升级前建议先备份 `./data`）：

- **GHCR 镜像部署（飞牛 NAS 推荐）**：在飞牛 **Docker → Compose** 中更新/拉取重建，或执行：
  ```bash
  docker compose pull && docker compose up -d
  ```
- **源码构建部署**：
  ```bash
  git pull
  docker compose up -d --build
  ```

升级后请按 `Ctrl+F5` 刷新浏览器，并退出重进原播放页面以避开旧的 302 直链缓存。
