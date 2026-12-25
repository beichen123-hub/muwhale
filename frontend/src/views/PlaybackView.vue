<script setup>
import { mobileUrl, singleAccount } from '../utils/mobileUrl'
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import {
  ListTodo,
  HardDrive,
  FolderOpen,
  SlidersHorizontal,
  ScrollText,
  RefreshCw,
  Download,
  Search,
  PlugZap,
  Copy,
  Check,
  Save,
  Trash2,
  Zap,
  Settings,
  ArrowRight,
  Folder,
} from 'lucide-vue-next'
import { api } from '../api/client'
import StrmTaskManager from '../components/StrmTaskManager.vue'
import PlaybackAccounts from '../components/PlaybackAccounts.vue'

const emit = defineEmits(['toast', 'settings', 'guide'])

const navSection = ref('tasks')
const navItems = [
  { id: 'tasks', label: '任务管理', icon: ListTodo },
  { id: 'accounts', label: '存储管理', icon: HardDrive },
  { id: 'browse', label: '存储浏览', icon: FolderOpen },
  { id: 'policy', label: '302 播放策略', icon: SlidersHorizontal },
  { id: 'logs', label: '播放日志', icon: ScrollText },
]

const state = ref(null)
const cfg = ref(null)
const dirty = ref(false)
const busy = ref(false)
const issue = ref('')
const clearing = ref(false)
const copiedKey = ref('')

// Browse tab: remote folders vs indexed STRM files
const browseMode = ref('indexed')
const browseAid = ref('')
const browseStores = ref([])
const remoteListing = ref(null)
const remoteError = ref('')

const term = ref('')
const page = ref(1)
const files = ref([])
const more = ref(false)

// Activity log filter
const eventFilter = ref('playback')

const modeOptions = [
  { value: 'auto', title: '智能回落', desc: '优先 302 直连，取链失败时自动回落为本服务原画中转' },
  { value: 'direct', title: '仅直连（推荐）', desc: '始终返回 302 / CDN 地址，不消耗 NAS 带宽中转' },
  { value: 'proxy', title: '仅原画中转', desc: '全部经由本服务代理转发原始文件流，兼容特殊播放器' },
]

const qualityOptions = [
  { value: 'dolby_vision', label: '杜比视界 / 最高' },
  { value: '4k', label: '4K' },
  { value: '2k', label: '2K' },
  { value: 'super', label: '超清' },
  { value: 'high', label: '高清' },
  { value: 'normal', label: '标清' },
  { value: 'low', label: '流畅' },
]

const names = { redirect: '302 跳转', playlist: 'HLS 列表', proxy: '原画中转', compat: '兼容中转', error: '异常', sync: '同步' }

const filteredEvents = computed(() => {
  const all = state.value?.events || []
  if (eventFilter.value === 'all') return all
  if (eventFilter.value === 'playback') return all.filter((e) => e.kind !== 'sync')
  return all.filter((e) => e.kind === eventFilter.value)
})

const embyProxyUrl = computed(() => {
  if (!state.value) return ''
  return state.value.config.base || `${location.protocol}//${location.hostname}:${state.value.ports.emby}`
})

const fntvProxyUrl = computed(() => {
  if (!state.value?.config?.fntv) return ''
  return `${location.protocol}//${location.hostname}:${state.value.ports.fntv}`
})

let timer,
  seq = 0,
  fileSeq = 0

function size(n) {
  if (!n || n < 1024) return (n || 0) + ' B'
  const i = Math.min(3, Math.floor(Math.log(n) / Math.log(1024)))
  return (n / 1024 ** i).toFixed(1) + ' ' + ['B', 'KB', 'MB', 'GB'][i]
}

function initForm() {
  const s = state.value
  const c = s.config
  cfg.value = {
    enabled: Boolean(c.enabled),
    emby: c.emby || '',
    fntv: c.fntv || '',
    base: c.base || `${location.protocol}//${location.hostname}:${s.ports.emby}`,
    tv_enabled: Boolean(c.tv_enabled),
    mode: c.mode || 'auto',
    quality: c.quality || 'dolby_vision',
    rewrite: Boolean(c.rewrite),
    force: c.force || '',
    rules: structuredClone(JSON.parse(JSON.stringify(c.rules || {}))),
    mobile: '',
  }
  clearing.value = false
  dirty.value = false
}

function resetRules() {
  if (!cfg.value) return
  cfg.value.rules = {}
  dirty.value = true
  toast('已重置客户端规则，保存后生效')
}

async function copyText(key, text) {
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    copiedKey.value = key
    toast('已复制地址')
    setTimeout(() => {
      if (copiedKey.value === key) copiedKey.value = ''
    }, 1800)
  } catch {
    toast('复制失败，请手动选中复制', 'error')
  }
}

async function importMobile(event) {
  const picker = event.target
  const file = picker.files?.[0]
  if (!file) return
  try {
    if (file.size > 1024 * 1024) throw Error()
    const data = JSON.parse(await file.text())
    const account = singleAccount(data)
    if (!account.mobile) throw Error()
    cfg.value.mobile = account.mobile
    clearing.value = false
    dirty.value = true
    toast('已读取移动端参数，保存播放策略后生效')
  } catch {
    toast('请选择单账号 Quark302 的有效 settings.json', 'error')
  } finally {
    picker.value = ''
  }
}

async function list(n = 1) {
  const stamp = ++fileSeq
  const result = await api.playbackFiles(term.value.trim(), n)
  if (stamp !== fileSeq) return
  page.value = n
  files.value = result.items
  more.value = result.more
}

async function loadRemote(path = '/', p = 1) {
  remoteError.value = ''
  if (!browseStores.value.length) {
    const sl = await api.storageList()
    browseStores.value = sl.items
  }
  if (!browseAid.value) {
    const ready = browseStores.value.find((s) => s.state === 'ready')
    browseAid.value = ready?.aid || browseStores.value[0]?.aid || ''
  }
  if (!browseAid.value) {
    remoteListing.value = null
    return
  }
  try {
    remoteListing.value = await api.storageFolders(browseAid.value, path, p)
  } catch (e) {
    remoteListing.value = null
    remoteError.value = e.message
  }
}

function openBrowseMode(mode) {
  browseMode.value = mode
  if (mode === 'remote') run(() => loadRemote('/'))
}

async function refresh(force = false) {
  const stamp = ++seq
  const s = await api.playbackStatus()
  if (stamp !== seq) return
  const prev = state.value
  state.value = s
  issue.value = ''
  if (!prev) initForm()
  if (force || !prev || s.count !== prev.count || (prev.pending && !s.pending)) {
    await list(page.value)
  }
}

function toast(text, type = 'success') {
  emit('toast', { text, type })
}

async function run(fn) {
  if (busy.value) return
  busy.value = true
  try {
    await fn()
  } catch (e) {
    toast(e.message, 'error')
  } finally {
    busy.value = false
  }
}

function save() {
  run(async () => {
    const mobile = clearing.value ? '' : mobileUrl(cfg.value.mobile)
    await api.savePlaybackConfig({ ...cfg.value, mobile, clear_mobile: clearing.value })
    cfg.value.mobile = ''
    await refresh(true)
    initForm()
    if (mobile) {
      const result = await api.cookieStorageTest('cineflow')
      toast('播放设置已保存 · ' + result.message, result.ok ? 'success' : 'error')
    } else toast('302 播放配置已保存')
  })
}

function action(op, payload) {
  run(async () => {
    const r = await api.playbackAction(op, payload)
    toast(r.message)
    await refresh()
  })
}

function download(f) {
  run(async () => {
    const url = URL.createObjectURL(await api.playlist(f.id, f.aid))
    const a = document.createElement('a')
    a.href = url
    a.download = f.path.split('/').pop() + '.m3u'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 30000)
  })
}

function poll() {
  if (!document.hidden && !busy.value) {
    refresh().catch((e) => {
      issue.value = e.message
    })
  }
}

onMounted(() => {
  poll()
  timer = setInterval(poll, 4000)
})
onBeforeUnmount(() => {
  clearInterval(timer)
  seq++
  fileSeq++
})
</script>

<template>
  <div class="play max-w-7xl mx-auto pb-10">
    <!-- SmartStrm-style Sidebar + Main Workspace -->
    <div class="flex flex-col lg:flex-row gap-5 items-start">
      <!-- Left Sidebar Rail -->
      <aside class="w-full lg:w-52 lg:sticky lg:top-24 shrink-0">
        <div class="rounded-2xl bg-surface border border-white/10 p-2.5 lg:p-3 space-y-2.5">
          <div class="hidden lg:flex items-center gap-2.5 px-2 pt-1 pb-2.5 border-b border-white/5">
            <div class="w-8 h-8 rounded-xl bg-gradient-to-br from-cyan-500/30 to-indigo-500/30 border border-cyan-400/30 flex items-center justify-center text-cyan-300">
              <Zap class="w-4 h-4" />
            </div>
            <div class="min-w-0">
              <div class="text-sm font-semibold text-white truncate">幕鲸 302</div>
              <div class="text-[11px] flex items-center gap-1.5" :class="state?.active?.length ? 'text-emerald-300' : 'text-slate-400'">
                <i class="w-1.5 h-1.5 rounded-full" :class="state?.active?.length ? 'bg-emerald-400' : 'bg-slate-500'" />
                {{ state?.active?.length ? '运行中' : state?.config?.enabled ? '未就绪' : '未启用' }}
              </div>
            </div>
          </div>

          <nav class="flex lg:flex-col gap-1 overflow-x-auto pb-0.5 lg:pb-0">
            <button
              v-for="item in navItems"
              :key="item.id"
              type="button"
              @click="navSection = item.id"
              class="flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-xs font-medium transition whitespace-nowrap shrink-0"
              :class="
                navSection === item.id
                  ? 'bg-cyan-500/15 text-cyan-200 border border-cyan-400/30'
                  : 'text-slate-400 hover:text-white hover:bg-white/5 border border-transparent'
              "
            >
              <span class="flex items-center gap-2.5">
                <component :is="item.icon" class="w-4 h-4" />
                {{ item.label }}
              </span>
              <span v-if="dirty && item.id === 'policy'" class="w-1.5 h-1.5 rounded-full bg-amber-400" title="有未保存修改" />
            </button>
          </nav>

          <div class="hidden lg:block pt-2 border-t border-white/5">
            <button
              type="button"
              @click="emit('settings')"
              class="w-full flex items-center gap-1.5 px-2.5 py-2 rounded-xl text-[11px] text-slate-400 hover:text-cyan-200 hover:bg-white/5 transition whitespace-nowrap"
            >
              <Settings class="w-3.5 h-3.5 shrink-0" />
              <span>主存储与刷新 → 设置</span>
            </button>
          </div>
        </div>
      </aside>

      <!-- Main Right Workspace -->
      <div class="flex-1 min-w-0 w-full space-y-4">
        <div
          v-if="dirty && cfg && navSection === 'policy'"
          class="rounded-xl bg-amber-500/10 border border-amber-400/30 px-4 py-2.5 flex items-center justify-between gap-3 flex-wrap"
        >
          <span class="text-xs text-amber-200">302 播放策略有未保存修改（切换左侧栏不会丢失）</span>
          <div class="flex gap-2">
            <button type="button" class="btn" :disabled="busy" @click="initForm">放弃修改</button>
            <button type="button" class="btn primary" :disabled="busy" @click="save"><Save />保存配置</button>
          </div>
        </div>

        <p v-if="issue" class="rounded-xl bg-rose-500/10 border border-rose-500/30 px-4 py-2.5 text-xs text-rose-300">
          {{ issue }}
        </p>

        <!-- 1. Tasks (Default SmartStrm-style Task Management View) -->
        <div v-show="navSection === 'tasks'" class="space-y-4">
          <StrmTaskManager
            :tv-available="Boolean(state?.tv_available)"
            :tv-enabled="Boolean(state?.config?.tv_enabled)"
            @toast="emit('toast', $event)"
            @go-accounts="navSection = 'accounts'"
            @go-policy="navSection = 'policy'"
          />

          <!-- Compact 302 Status Strip under Tasks -->
          <div v-if="state" class="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div class="panel p-3.5">
              <p class="hint">已索引 STRM</p>
              <strong class="text-lg font-bold text-white tabular-nums">{{ state.count }}</strong>
            </div>
            <div class="panel p-3.5">
              <p class="hint">302 跳转</p>
              <strong class="text-lg font-bold text-emerald-300 tabular-nums">{{ state.stats.redirect }}</strong>
            </div>
            <div class="panel p-3.5">
              <p class="hint">HLS 列表</p>
              <strong class="text-lg font-bold text-cyan-300 tabular-nums">{{ state.stats.playlist }}</strong>
            </div>
            <div class="panel p-3.5">
              <p class="hint">本机中转总量</p>
              <strong class="text-lg font-bold tabular-nums" :class="state.stats.bytes ? 'text-amber-300' : 'text-white'">
                {{ size(state.stats.bytes) }}
              </strong>
            </div>
          </div>
        </div>

        <!-- 2. Storage / Playback Accounts (TV QR Auth) -->
        <div v-show="navSection === 'accounts'">
          <PlaybackAccounts @toast="emit('toast', $event)" @settings="emit('settings')" @guide="emit('guide')" />
        </div>

        <!-- 3. Storage Browse (Indexed Files + Remote Cloud Folders) -->
        <section v-show="navSection === 'browse'" class="panel space-y-4">
          <div class="flex items-center justify-between gap-3 flex-wrap">
            <div class="flex items-center gap-2">
              <button
                type="button"
                class="px-3.5 py-1.5 rounded-lg text-xs border transition"
                :class="browseMode === 'indexed' ? 'bg-cyan-500/20 border-cyan-400/50 text-cyan-200 font-medium' : 'bg-canvas/60 border-white/10 text-slate-400'"
                @click="openBrowseMode('indexed')"
              >
                已索引视频（取链 / M3U）
              </button>
              <button
                type="button"
                class="px-3.5 py-1.5 rounded-lg text-xs border transition"
                :class="browseMode === 'remote' ? 'bg-cyan-500/20 border-cyan-400/50 text-cyan-200 font-medium' : 'bg-canvas/60 border-white/10 text-slate-400'"
                @click="openBrowseMode('remote')"
              >
                网盘目录浏览
              </button>
            </div>
            <form v-if="browseMode === 'indexed'" class="flex gap-2 min-w-0" @submit.prevent="run(() => list())">
              <input aria-label="搜索文件" placeholder="搜索文件名或路径" v-model="term" />
              <button class="btn" aria-label="搜索"><Search /></button>
            </form>
          </div>

          <!-- Indexed Files Table -->
          <div v-show="browseMode === 'indexed'" class="space-y-3">
            <div class="overflow-x-auto">
              <table class="w-full text-xs text-left min-w-[540px]">
                <thead class="text-slate-400 border-b border-white/10">
                  <tr>
                    <th class="py-2 pr-3">路径</th>
                    <th class="py-2 px-3 w-28">账号</th>
                    <th class="py-2 pl-3 text-right w-40">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="f in files" :key="f.aid + ':' + f.id" class="border-b border-white/5 hover:bg-white/[0.02]">
                    <td class="py-2.5 pr-3 break-all text-slate-200 font-mono text-[11px]">{{ f.path }}</td>
                    <td class="py-2.5 px-3 text-slate-400 font-mono text-[11px]">{{ f.aid || 'cineflow' }}</td>
                    <td class="py-2.5 pl-3">
                      <div class="flex justify-end gap-2">
                        <button
                          type="button"
                          class="btn py-1.5"
                          :disabled="busy"
                          @click="action('probe/' + encodeURIComponent(f.id) + '?' + new URLSearchParams({ aid: f.aid || 'cineflow' }))"
                        >
                          取链测试
                        </button>
                        <button type="button" class="btn py-1.5" :disabled="busy" @click="download(f)">
                          <Download />M3U
                        </button>
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
              <p v-if="!files.length" class="hint py-8 text-center">暂无已索引视频。在「任务管理」运行同步任务或使用普通 Cookie 同步后会出现在这里。</p>
            </div>
            <div v-if="page > 1 || more" class="flex items-center justify-end gap-3">
              <button type="button" class="btn" :disabled="page === 1" @click="run(() => list(page - 1))">上一页</button>
              <span class="text-xs text-slate-400">第 {{ page }} 页</span>
              <button type="button" class="btn" :disabled="!more" @click="run(() => list(page + 1))">下一页</button>
            </div>
            <p class="hint">M3U 播放列表含私密签名地址，请勿公开分享。</p>
          </div>

          <!-- Remote Cloud Folder Browser (Cookie & TV) -->
          <div v-show="browseMode === 'remote'" class="space-y-3">
            <div v-if="!browseStores.length" class="hint py-6 text-center">
              暂无可浏览的网盘账号，请先在「存储管理」配置夸克 Cookie 账号。
            </div>
            <template v-else>
              <div class="flex flex-wrap items-center gap-2">
                <select v-model="browseAid" @change="run(() => loadRemote('/'))" class="w-auto min-w-[200px]">
                  <option v-for="s in browseStores" :key="s.aid" :value="s.aid">{{ s.name }}</option>
                </select>
                <button type="button" class="btn" :disabled="busy" @click="run(() => loadRemote('/'))">根目录</button>
                <button
                  type="button"
                  class="btn"
                  :disabled="busy || !remoteListing || remoteListing.path === '/'"
                  @click="run(() => loadRemote(remoteListing.path.split('/').slice(0, -1).join('/') || '/'))"
                >
                  上一级
                </button>
                <span class="text-xs font-mono text-cyan-200 break-all">{{ remoteListing?.path || '/' }}</span>
              </div>
              <p v-if="remoteError" class="text-xs text-rose-300">{{ remoteError }}</p>
              <div v-else-if="remoteListing" class="grid sm:grid-cols-2 md:grid-cols-3 gap-2">
                <button
                  v-for="d in remoteListing.folders"
                  :key="d.path"
                  type="button"
                  class="flex items-center gap-2 rounded-xl bg-canvas/70 border border-white/10 hover:border-cyan-400/40 px-3 py-2.5 text-xs text-slate-200 transition text-left"
                  @click="run(() => loadRemote(d.path))"
                >
                  <Folder class="w-4 h-4 text-cyan-300 shrink-0" />
                  <span class="truncate">{{ d.name }}</span>
                </button>
                <p v-if="!remoteListing.folders.length" class="hint col-span-full py-4">此目录下没有子文件夹。</p>
              </div>
            </template>
          </div>
        </section>

        <!-- 4. 302 Proxy & Playback Policy -->
        <form v-show="navSection === 'policy'" v-if="state && cfg" class="space-y-4" @submit.prevent="save">
          <!-- Proxy Endpoints Strip -->
          <section class="panel space-y-3">
            <div class="flex items-center justify-between gap-2 flex-wrap">
              <h3><Zap />302 播放网关与代理入口</h3>
              <button class="btn primary" :disabled="busy"><Save />保存策略</button>
            </div>
            <div class="grid sm:grid-cols-2 gap-3">
              <div class="rounded-xl bg-canvas/70 border border-white/10 px-3.5 py-2.5 flex items-center justify-between gap-2">
                <div class="min-w-0">
                  <div class="text-[11px] text-slate-400">Emby 302 入口（端口 {{ state.ports.emby }}）</div>
                  <div class="text-xs font-mono text-cyan-200 truncate mt-0.5">{{ embyProxyUrl }}</div>
                </div>
                <button type="button" class="btn shrink-0" @click="copyText('emby', embyProxyUrl)">
                  <Check v-if="copiedKey === 'emby'" class="text-emerald-300" /><Copy v-else />
                </button>
              </div>
              <div class="rounded-xl bg-canvas/70 border border-white/10 px-3.5 py-2.5 flex items-center justify-between gap-2">
                <div class="min-w-0">
                  <div class="text-[11px] text-slate-400">飞牛影视入口（试验端口 {{ state.ports.fntv }}）</div>
                  <div class="text-xs font-mono text-slate-200 truncate mt-0.5">{{ fntvProxyUrl || '未配置' }}</div>
                </div>
                <button v-if="fntvProxyUrl" type="button" class="btn shrink-0" @click="copyText('fntv', fntvProxyUrl)">
                  <Check v-if="copiedKey === 'fntv'" class="text-emerald-300" /><Copy v-else />
                </button>
              </div>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-[1fr_auto_1fr_auto_1fr] gap-2 items-center text-[11px] pt-1">
              <div class="rounded-lg bg-canvas/50 border border-white/5 px-3 py-2 text-slate-300">① 客户端连代理入口</div>
              <ArrowRight class="w-3.5 h-3.5 text-slate-500 hidden sm:block justify-self-center" />
              <div class="rounded-lg bg-canvas/50 border border-cyan-400/20 px-3 py-2 text-cyan-200">② 网关返回 HTTP 302</div>
              <ArrowRight class="w-3.5 h-3.5 text-slate-500 hidden sm:block justify-self-center" />
              <div class="rounded-lg bg-canvas/50 border border-emerald-400/20 px-3 py-2 text-emerald-200">③ 夸克 CDN 直连（Cookie + 移动参数）</div>
            </div>
          </section>

          <!-- Services & Upstream -->
          <section class="panel space-y-4">
            <div class="grid sm:grid-cols-1 gap-3">
              <label
                class="toggle-card rounded-xl border p-3.5 cursor-pointer transition"
                :class="cfg.enabled ? 'bg-cyan-500/10 border-cyan-400/40' : 'bg-canvas/60 border-white/10'"
              >
                <span>
                  <span class="block text-sm font-medium text-white">启用内置 302 播放网关（Cookie + 移动端参数）</span>
                  <span class="hint">监听端口 {{ state.ports.emby }}，支持多账号独立配置、原画回落与 302 直连</span>
                </span>
                <input type="checkbox" v-model="cfg.enabled" @change="dirty = true" />
              </label>
            </div>

            <div class="grid sm:grid-cols-2 gap-4">
              <label>
                <span>Emby 真实后端地址</span>
                <input v-model.trim="cfg.emby" @input="dirty = true" placeholder="http://192.168.1.10:8096" type="url" />
              </label>
              <label>
                <span>飞牛影视后端地址（可选）</span>
                <input v-model.trim="cfg.fntv" @input="dirty = true" placeholder="可选，兼容接口地址" type="url" />
              </label>
              <label class="sm:col-span-2">
                <span>写入 STRM 的播放入口 URL</span>
                <input v-model.trim="cfg.base" @input="dirty = true" type="url" :required="cfg.enabled" />
              </label>
            </div>

            <div class="flex flex-wrap gap-2">
              <button
                type="button"
                class="btn"
                :disabled="busy"
                v-for="k in ['emby', 'fntv'].filter((k) => state.config[k])"
                :key="k"
                @click="action('check/' + k)"
              >
                <PlugZap />检测已保存的{{ k === 'emby' ? ' Emby' : '飞牛' }}
              </button>
              <button type="button" class="btn" :disabled="busy" @click="action('clear')">
                <Trash2 />清空直链缓存
              </button>
            </div>
          </section>

          <!-- Mode, Quality, Rules -->
          <section class="panel space-y-5">
            <div class="space-y-2">
              <span class="text-xs text-slate-300 font-medium">播放模式</span>
              <div class="grid sm:grid-cols-3 gap-3">
                <button
                  v-for="opt in modeOptions"
                  :key="opt.value"
                  type="button"
                  @click="cfg.mode = opt.value; dirty = true"
                  class="text-left rounded-xl border p-3.5 transition"
                  :class="cfg.mode === opt.value ? 'bg-cyan-500/15 border-cyan-400/50 text-white' : 'bg-canvas/60 border-white/10 text-slate-300 hover:bg-white/5'"
                >
                  <div class="text-xs font-semibold">{{ opt.title }}</div>
                  <p class="text-[11px] text-slate-400 mt-1 leading-relaxed">{{ opt.desc }}</p>
                </button>
              </div>
            </div>

            <div class="space-y-2">
              <span class="text-xs text-slate-300 font-medium">转码最高画质</span>
              <div class="flex flex-wrap gap-2">
                <button
                  v-for="q in qualityOptions"
                  :key="q.value"
                  type="button"
                  @click="cfg.quality = q.value; dirty = true"
                  class="px-3 py-1.5 rounded-lg text-xs border transition"
                  :class="cfg.quality === q.value ? 'bg-cyan-500/20 border-cyan-400/50 text-cyan-200 font-medium' : 'bg-canvas/60 border-white/10 text-slate-300 hover:bg-white/5'"
                >
                  {{ q.label }}
                </button>
              </div>
            </div>

            <div class="grid sm:grid-cols-2 gap-4 items-start">
              <label class="check rounded-xl bg-canvas/60 border border-white/10 p-3 cursor-pointer">
                <input v-model="cfg.rewrite" @change="dirty = true" type="checkbox" />
                <span>自动为 Hills / Yamby 补全 HLS 分片地址（其他客户端默认 302）</span>
              </label>
              <label>
                <span>强制中转关键词（逗号分隔）</span>
                <input v-model="cfg.force" @input="dirty = true" placeholder="例如：REMUX,杜比" />
              </label>
            </div>

            <div class="space-y-2.5 pt-2 border-t border-white/5">
              <div class="flex items-center justify-between">
                <span class="text-xs font-medium text-slate-200">客户端分流规则</span>
                <button type="button" class="text-xs text-cyan-300 hover:underline" @click="resetRules">恢复全部默认</button>
              </div>
              <p class="hint">仅原画中转对所有客户端生效。智能回落时，指定的客户端规则优先于文件名关键词。</p>
              <p class="hint">Yamby 等播放器遇到杜比解码错误时，可选择「MKV 杜比标记兼容」。仅智能回落模式生效。检测到 H.264 与杜比视界标记冲突时，视频会经过 NAS，消耗上传带宽。</p>
              <p v-if="cfg.mode !== 'auto' && Object.values(cfg.rules).includes('compat')" class="text-xs text-amber-300">当前模式下兼容规则未生效，请切换为智能回落。</p>
              <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
                <label v-for="client in state.clients" :key="client">
                  {{ client }}
                  <select :value="cfg.rules[client] || ''" @change="cfg.rules[client] = $event.target.value; dirty = true">
                    <option value="">跟随默认</option>
                    <option value="redirect">HLS 直接 302</option>
                    <option value="playlist">补全 HLS 列表</option>
                    <option value="compat">MKV 杜比标记兼容</option>
                    <option value="proxy">强制原画中转</option>
                  </select>
                </label>
              </div>
            </div>

            <details class="pt-3 border-t border-white/5">
              <summary class="text-xs text-cyan-300 cursor-pointer">
                主存储账号移动端参数（与「存储管理 → 主存储账号」同步）
              </summary>
              <div class="space-y-2.5 mt-3">
                <label>
                  夸克移动端请求 URL
                  <input
                    v-model.trim="cfg.mobile"
                    @input="dirty = true"
                    type="password"
                    autocomplete="new-password"
                    :disabled="clearing"
                    :placeholder="state.config.has_mobile ? '已保存，留空不修改' : '本人账号的完整移动端请求 URL'"
                  />
                </label>
                <div class="flex flex-wrap items-center gap-2">
                  <label class="btn cursor-pointer">
                    从 Quark302 导入<input type="file" class="hidden" accept=".json" @change="importMobile" />
                  </label>
                  <button type="button" class="btn text-cyan-300 border-cyan-400/30" @click="emit('guide')">
                    查看抓包指南 →
                  </button>
                  <span class="hint">{{ cfg.mobile ? '移动端参数待保存' : '仅读取单账号 settings.json 中的移动端 URL' }}</span>
                </div>
                <label v-if="state.config.has_mobile" class="check cursor-pointer">
                  <input type="checkbox" v-model="clearing" @change="dirty = true" />清除已保存的移动端参数
                </label>
              </div>
              <div v-if="state.tv_available" class="pt-3 mt-3 border-t border-white/5">
                <label class="check cursor-pointer text-slate-400">
                  <input type="checkbox" v-model="cfg.tv_enabled" @change="dirty = true" />
                  可选：启用夸克 TV 扫码播放（实验性，受官方设备数量限制）
                </label>
              </div>
            </details>
          </section>
        </form>

        <!-- 5. Logs -->
        <section v-show="navSection === 'logs'" class="panel space-y-4">
          <div class="flex items-center justify-between gap-3 flex-wrap">
            <div>
              <h3><ScrollText />播放与代理活动日志</h3>
              <p class="hint mt-0.5">302 表示服务已发出跳转（不代表终端已完成解码播放）；中转量重启后清零。</p>
            </div>
            <button type="button" class="btn" @click="run(() => refresh(true))"><RefreshCw />刷新</button>
          </div>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="[k, lbl] in [
                ['playback', '仅播放'],
                ['redirect', '302 跳转'],
                ['playlist', 'HLS 列表'],
                ['proxy', '原画中转'],
                ['compat', '兼容中转'],
                ['error', '异常'],
                ['all', '全部'],
              ]"
              :key="k"
              type="button"
              @click="eventFilter = k"
              class="px-3 py-1.5 rounded-lg text-xs border transition"
              :class="eventFilter === k ? 'bg-cyan-500/20 border-cyan-400/50 text-cyan-200' : 'bg-canvas/60 border-white/10 text-slate-400 hover:text-white'"
            >
              {{ lbl }}
            </button>
          </div>
          <p v-if="!filteredEvents.length" class="hint py-6 text-center">暂无对应活动记录。</p>
          <div v-else class="overflow-x-auto">
            <table class="w-full text-xs text-left min-w-[580px]">
              <thead class="text-slate-400 border-b border-white/10">
                <tr>
                  <th class="py-2 pr-3 w-20">时间</th>
                  <th class="py-2 px-2 w-24">类型</th>
                  <th class="py-2 px-2">内容</th>
                  <th class="py-2 px-2 w-24">客户端</th>
                  <th class="py-2 pl-2 text-right w-24">流量</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(e, i) in filteredEvents" :key="i" class="border-b border-white/5">
                  <td class="py-2.5 pr-3 text-slate-500 tabular-nums">{{ new Date(e.time * 1000).toLocaleTimeString('zh-CN', { hour12: false }) }}</td>
                  <td class="py-2.5 px-2">
                    <span
                      class="px-2 py-0.5 rounded-md text-[11px]"
                      :class="e.kind === 'error' ? 'bg-rose-500/15 text-rose-300' : ['proxy', 'compat'].includes(e.kind) ? 'bg-amber-500/15 text-amber-300' : e.kind === 'sync' ? 'bg-white/10 text-slate-300' : 'bg-emerald-500/15 text-emerald-300'"
                    >
                      {{ names[e.kind] }}
                    </span>
                  </td>
                  <td class="py-2.5 px-2 break-all text-slate-200">
                    {{ e.name }}
                    <span v-if="e.detail" class="block text-[11px] text-slate-400 mt-0.5">{{ e.detail }}</span>
                  </td>
                  <td class="py-2.5 px-2 text-slate-400">{{ e.client || '—' }}</td>
                  <td class="py-2.5 pl-2 text-right text-slate-300 tabular-nums">{{ e.size ? size(e.size) : '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.panel { @apply bg-surface border border-white/10 rounded-2xl p-4 sm:p-5; }
h3 { @apply flex gap-2 items-center text-sm text-white font-semibold; }
h3 svg { @apply w-4 h-4 text-cyan-300; }
.hint { @apply text-xs text-slate-400 leading-relaxed; }
label { @apply grid min-w-0 gap-1.5 text-xs text-slate-300; }
.check { @apply flex items-center gap-2; }
.toggle-card { @apply flex items-center justify-between gap-3; }
.play input:not([type='checkbox']), select { @apply bg-canvas border border-white/10 rounded-lg px-3 py-2 text-xs text-white w-full min-w-0 outline-none focus:border-cyan-400/60; }
input[type='checkbox'] { @apply accent-cyan-400 w-4 h-4 shrink-0; }
.btn { @apply inline-flex items-center justify-center gap-1.5 bg-white/5 border border-white/10 text-slate-200 hover:bg-white/10 disabled:opacity-40 px-3 py-2 rounded-lg text-xs whitespace-nowrap transition; }
.btn svg { @apply w-3.5 h-3.5; }
.primary { @apply bg-cyan-400 hover:bg-cyan-300 text-slate-950 font-semibold border-cyan-300; }
</style>
