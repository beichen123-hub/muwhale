<script setup>
import { ref } from 'vue'
import { ArrowLeft, Copy, Check, Smartphone, Monitor, Zap, FileJson, AlertTriangle, ShieldAlert } from 'lucide-vue-next'

const emit = defineEmits(['back', 'toast'])

const tab = ref('ios')
const copiedKey = ref('')

const tabs = [
  { id: 'zero', label: '零抓包先用', icon: Zap },
  { id: 'ios', label: 'iPhone / iPad（最推荐）', icon: Smartphone },
  { id: 'emulator', label: '电脑安卓模拟器（免 Root 真机）', icon: Monitor },
  { id: 'reuse', label: '复用已有参数', icon: FileJson },
]

async function copy(key, text) {
  try {
    await navigator.clipboard.writeText(text)
    copiedKey.value = key
    emit('toast', { type: 'success', text: `已复制：${text}` })
    setTimeout(() => {
      if (copiedKey.value === key) copiedKey.value = ''
    }, 1800)
  } catch {
    emit('toast', { type: 'error', text: '复制失败，请手动选中复制' })
  }
}
</script>

<template>
  <div class="max-w-4xl mx-auto space-y-5 pb-12">
    <!-- Top Header + Back -->
    <div class="flex items-center justify-between gap-3 flex-wrap">
      <div class="flex items-center gap-3">
        <button
          type="button"
          @click="emit('back')"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-xs text-slate-200 transition"
        >
          <ArrowLeft class="w-4 h-4" />
          返回 302 播放中心
        </button>
        <div>
          <h2 class="text-lg font-semibold text-white">夸克移动端参数获取指南</h2>
          <p class="text-xs text-slate-400 mt-0.5">不需要 Root 你的主力安卓手机 · 一次获取即可开启纯 302 直连</p>
        </div>
      </div>
    </div>

    <!-- Why this guide exists -->
    <section class="rounded-2xl bg-gradient-to-r from-cyan-500/10 via-surface to-indigo-500/10 border border-cyan-400/20 p-4 sm:p-5 space-y-2.5">
      <div class="text-sm font-semibold text-white">先搞清楚：我一定需要抓移动端参数吗？</div>
      <div class="grid sm:grid-cols-2 gap-3 text-xs">
        <div class="rounded-xl bg-canvas/70 border border-white/10 p-3.5 space-y-1">
          <div class="font-semibold text-emerald-300">只填网页 Cookie（零抓包，最省事）</div>
          <p class="text-slate-400 leading-relaxed">
            播放模式保持默认的「智能回落」，云幕会自动使用桌面端接口拉取原画流中转播放。适合家里千兆局域网观看，完全不用抓包。
          </p>
        </div>
        <div class="rounded-xl bg-canvas/70 border border-cyan-400/25 p-3.5 space-y-1">
          <div class="font-semibold text-cyan-300">Cookie + 移动端参数（纯 302 直连）</div>
          <p class="text-slate-400 leading-relaxed">
            播放器直接向夸克 CDN 拉流，不占用家庭上传带宽，也不受夸克 TV 设备数量限制。后续随时补填即可生效，无需重扫 STRM。
          </p>
        </div>
      </div>
    </section>

    <!-- Method Tabs -->
    <div class="flex flex-wrap gap-2">
      <button
        v-for="item in tabs"
        :key="item.id"
        type="button"
        @click="tab = item.id"
        class="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-medium border transition"
        :class="
          tab === item.id
            ? 'bg-cyan-500/20 border-cyan-400/50 text-cyan-200'
            : 'bg-surface border-white/10 text-slate-400 hover:text-white hover:bg-white/5'
        "
      >
        <component :is="item.icon" class="w-4 h-4" />
        {{ item.label }}
      </button>
    </div>

    <!-- Quick Copy Keywords Bar -->
    <section class="rounded-2xl bg-surface border border-white/10 p-4 flex flex-wrap items-center justify-between gap-3">
      <div class="text-xs text-slate-300">
        抓包时要筛选的域名：<code class="px-2 py-0.5 rounded bg-canvas text-cyan-300 font-mono">drive-m.quark.cn</code>
        <span class="text-slate-500 mx-2">·</span>
        必需参数：<code class="px-1.5 py-0.5 rounded bg-canvas text-slate-200 font-mono">kps</code>
        <code class="px-1.5 py-0.5 rounded bg-canvas text-slate-200 font-mono ml-1">sign</code>
        <code class="px-1.5 py-0.5 rounded bg-canvas text-slate-200 font-mono ml-1">vcode</code>
        <code class="px-1.5 py-0.5 rounded bg-canvas text-slate-200 font-mono ml-1">ut</code>
      </div>
      <button
        type="button"
        @click="copy('domain', 'drive-m.quark.cn')"
        class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/15 text-xs text-slate-200 transition"
      >
        <Check v-if="copiedKey === 'domain'" class="w-3.5 h-3.5 text-emerald-300" />
        <Copy v-else class="w-3.5 h-3.5" />
        复制过滤域名
      </button>
    </section>

    <!-- Tab Contents -->
    <section v-if="tab === 'zero'" class="rounded-2xl bg-surface border border-white/10 p-5 space-y-4">
      <h3 class="text-sm font-semibold text-white">方案一：零抓包直接使用原画中转</h3>
      <ol class="space-y-3 text-xs text-slate-300 list-decimal pl-5 leading-relaxed">
        <li>打开浏览器登录 <code class="text-cyan-300">https://pan.quark.cn</code>，按 <kbd class="px-1.5 py-0.5 rounded bg-canvas border border-white/10">F12</kbd> 打开「网络 / Network」面板。</li>
        <li>刷新页面，任意点一个 <code class="text-cyan-300">drive-pc.quark.cn</code> 请求，复制请求头中的完整 <code class="text-cyan-300">Cookie</code>。</li>
        <li>把 Cookie 粘贴到云幕 <b>「设置 → 1. 存储账号」</b>（或 <b>「播放 → 存储管理 → + 添加夸克账号」</b>），移动端参数留空即可。</li>
        <li>确认 <b>「播放 → 302 播放策略」</b> 中播放模式为 <b>「智能回落」</b>（默认）。</li>
        <li>在 <b>「播放 → 任务管理」</b> 添加目录同步任务，Emby 扫描完成后即可直接点播原画（已修复夸克大文件 4K 限制）。</li>
      </ol>
    </section>

    <section v-if="tab === 'ios'" class="rounded-2xl bg-surface border border-white/10 p-5 space-y-4">
      <h3 class="text-sm font-semibold text-white">方案二：iPhone / iPad 免越狱抓包（最简单，约 2 分钟）</h3>
      <ol class="space-y-3 text-xs text-slate-300 list-decimal pl-5 leading-relaxed">
        <li>在 App Store 安装 <b>ProxyPin</b>（开源免费）或 <b>Stream</b>。</li>
        <li>打开抓包工具，按引导 <b>安装 CA 描述文件</b>。</li>
        <li>前往 iOS <b>设置 → 通用 → 关于本机 → 证书信任设置</b>，打开刚刚安装的证书完全信任开关。</li>
        <li>回到抓包工具，过滤域名填入 <code class="px-1.5 py-0.5 rounded bg-canvas text-cyan-300 font-mono">drive-m.quark.cn</code>，点击 <b>开始抓包</b>。</li>
        <li>打开 <b>夸克 App → 网盘</b>，随便点开一个视频播放（等画面出来 2–3 秒即可）。</li>
        <li>切回抓包工具，找到路径类似 <code class="px-1.5 py-0.5 rounded bg-canvas text-slate-200 font-mono">/1/clouddrive/file/v2/play/project?...</code> 的请求。</li>
        <li>确认 URL 同时包含 <b>kps / sign / vcode / ut</b> 四个参数，长按 <b>复制完整 URL</b>。</li>
        <li>回到云幕 <b>「播放 → 存储管理 → 编辑 / 改名」</b>，直接粘贴保存（支持粘贴完整 URL 或整段 cURL，系统自动校验）。</li>
      </ol>
    </section>

    <section v-if="tab === 'emulator'" class="rounded-2xl bg-surface border border-white/10 p-5 space-y-4">
      <h3 class="text-sm font-semibold text-white">方案三：电脑安卓模拟器 + ProxyPin / Reqable（免 Root 主力手机）</h3>
      <p class="text-xs text-amber-200 bg-amber-500/10 border border-amber-400/25 rounded-xl px-3.5 py-2.5">
        Android 7+（尤其 Android 11+）真机在没有 Root 时无法把证书装为系统证书，容易抓不到 HTTPS 明文；使用电脑模拟器只需勾选一次 Root，完全不影响你的主力手机。
      </p>
      <ol class="space-y-3 text-xs text-slate-300 list-decimal pl-5 leading-relaxed">
        <li>在电脑安装 <b>MuMu 模拟器</b> 或 <b>雷电模拟器</b>。</li>
        <li>打开模拟器设置 → 勾选 <b>「开启 Root 权限」</b>（通常就是一个开关），重启模拟器。</li>
        <li>在模拟器里安装 <b>夸克 App</b> 以及 <b>ProxyPin</b>（或 <b>Reqable</b>）。</li>
        <li>打开抓包工具，按提示点击 <b>「一键安装为系统证书」</b>。</li>
        <li>开始抓包，在模拟器登录夸克 App 并随便点开一个视频播放。</li>
        <li>在抓包工具中搜索 <code class="px-1.5 py-0.5 rounded bg-canvas text-cyan-300 font-mono">drive-m.quark.cn</code>，找到包含 <b>kps / sign / vcode / ut</b> 的请求并复制完整 URL（或 cURL）。</li>
        <li>粘贴到云幕 <b>「播放 → 存储管理 → 编辑 / 改名 → 夸克移动端请求 URL」</b> 保存。</li>
      </ol>
    </section>

    <section v-if="tab === 'reuse'" class="rounded-2xl bg-surface border border-white/10 p-5 space-y-4">
      <h3 class="text-sm font-semibold text-white">方案四：直接复用已有参数（免重抓）</h3>
      <ul class="space-y-3 text-xs text-slate-300 list-disc pl-5 leading-relaxed">
        <li><b>之前用过单账号版 Quark302</b>：在云幕「添加 / 编辑夸克账号」表单右上角直接点击 <b>「从 Quark302 JSON 导入」</b>，会自动读取并填充移动端 URL。</li>
        <li><b>已经在其他工具里保存过完整链接</b>：直接粘贴完整 URL 或抓包工具导出的 <b>cURL 命令</b>，输入框会自动提取 <code class="text-cyan-300">drive-m.quark.cn</code> 地址并实时检查是否齐全。</li>
        <li><b>多账号说明</b>：每个夸克账号需要分别获取对应的 Cookie 和移动端参数；切换夸克 App 账号后重复一次点播抓包即可。</li>
      </ul>
    </section>

    <!-- Troubleshooting Table -->
    <section class="rounded-2xl bg-surface border border-white/10 p-5 space-y-3">
      <h3 class="text-sm font-semibold text-white flex items-center gap-2">
        <AlertTriangle class="w-4 h-4 text-amber-300" />
        常见报错速查
      </h3>
      <div class="overflow-x-auto">
        <table class="w-full text-xs text-left min-w-[500px]">
          <thead class="text-slate-400 border-b border-white/10">
            <tr>
              <th class="py-2 pr-3 w-44">报错提示</th>
              <th class="py-2 px-3">常见原因与解决方法</th>
            </tr>
          </thead>
          <tbody class="text-slate-300">
            <tr class="border-b border-white/5">
              <td class="py-2.5 pr-3 font-mono text-rose-300">移动端 401 / 31001</td>
              <td class="py-2.5 px-3">若电脑端检测正常，保留原 Cookie。在同账号已登录的夸克 App 中打开最近文件，重新获取移动端 URL。保存后检查取链结果，无需重扫 STRM。</td>
            </tr>
            <tr class="border-b border-white/5">
              <td class="py-2.5 pr-3 font-mono text-rose-300">电脑端 401 / 50052</td>
              <td class="py-2.5 px-3">请检查电脑端账号登录状态，必要时重新登录 pan.quark.cn 更新 Cookie。</td>
            </tr>
            <tr class="border-b border-white/5">
              <td class="py-2.5 pr-3 font-mono text-amber-300">plf_invalid</td>
              <td class="py-2.5 px-3">移动端 URL 不完整或抓错接口，请确认是 <code class="text-slate-200">https://drive-m.quark.cn/1/clouddrive/...</code> 完整链接。</td>
            </tr>
            <tr class="border-b border-white/5">
              <td class="py-2.5 pr-3 font-mono text-amber-300">缺少 kps/sign/vcode/ut</td>
              <td class="py-2.5 px-3">该请求不带完整移动端签名参数，请在抓包列表中换一条播放/成长接口请求。</td>
            </tr>
            <tr>
              <td class="py-2.5 pr-3 font-mono text-slate-300">真机抓包无网络/乱码</td>
              <td class="py-2.5 px-3">Android 高版本未信任用户证书，请改用「方案三：电脑安卓模拟器」或「方案二：iPhone/iPad」。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- Security Notice -->
    <section class="rounded-2xl bg-rose-500/10 border border-rose-500/25 p-4 flex items-start gap-3 text-xs text-rose-200">
      <ShieldAlert class="w-5 h-5 shrink-0 mt-0.5 text-rose-300" />
      <div class="leading-relaxed">
        <b>安全提醒：</b>Cookie 和移动端参数（<code class="font-mono">kps / sign / vcode / ut</code>）等同于你的个人夸克登录凭证，仅填写在自己私有的云幕后台中，切勿发送给他人、公开截图或提交到 GitHub。
      </div>
    </section>

    <div class="flex justify-center pt-2">
      <button
        type="button"
        @click="emit('back')"
        class="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-cyan-400 hover:bg-cyan-300 text-slate-950 font-semibold text-sm transition"
      >
        <ArrowLeft class="w-4 h-4" />
        返回 302 播放中心填写参数
      </button>
    </div>
  </div>
</template>
