<script setup>
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { FolderSync, RefreshCw, Save, ArrowRight, PlugZap, Link2 } from 'lucide-vue-next'
import { api } from '../api/client'

const props = defineProps({
  refreshKey: { type: Number, default: 0 },
  directories: { type: Array, default: () => [] },
})
const emit = defineEmits(['toast', 'playback'])

const state = ref(null)
const stores = ref([])
const taskCount = ref(0)
const form = ref({
  emby: '',
  mount: '/strm',
  transfer_tv_aid: '',
  confirm_transfer_account: false,
  emby_refresh: false,
  emby_key: '',
})
const clearEmbyKey = ref(false)
const dirty = ref(false)
const busy = ref(false)
const error = ref('')
const manualDir = ref('')

const stateLabel = {
  ready: '已授权',
  unbound: '未授权',
  scan: '等待扫码',
  expired: '过期',
  pending: '待确认',
  device_limit: '设备超限',
  token_invalid: '令牌失效',
  unavailable: '不可用',
}

const toast = (text, type = 'success') => emit('toast', { type, text })
let timer

function syncFormFromState(s) {
  form.value = {
    emby: s.config.emby || '',
    mount: s.config.mount || '/strm',
    transfer_tv_aid: s.config.transfer_tv_aid || '',
    confirm_transfer_account: false,
    emby_refresh: Boolean(s.config.emby_refresh),
    emby_key: '',
  }
  clearEmbyKey.value = false
  dirty.value = false
}

async function load(forceForm = false) {
  const [st, sl, tl] = await Promise.all([api.playbackStatus(), api.storageList(), api.taskList()])
  state.value = st
  stores.value = sl.items
  taskCount.value = tl.items.length
  if (forceForm || !dirty.value) syncFormFromState(st)
}

async function run(fn) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await fn()
  } catch (e) {
    error.value = e.message
    toast(e.message, 'error')
  } finally {
    busy.value = false
  }
}

function saveIntegration() {
  run(async () => {
    await api.saveIntegrationConfig({
      ...form.value,
      clear_emby_key: clearEmbyKey.value,
    })
    await load(true)
    toast('STRM 联动与 Emby 刷新配置已保存')
  })
}

function action(op, payload) {
  run(async () => {
    const r = await api.playbackAction(op, payload)
    toast(r.message)
    await load(false)
  })
}

watch(() => props.refreshKey, () => {
  load(false).catch(() => {})
})

onMounted(() => {
  run(() => load(true))
  timer = setInterval(() => {
    if (!busy.value && !document.hidden) {
      api.playbackStatus().then((st) => {
        if (state.value) state.value = { ...state.value, emby_scan: st.emby_scan, job: st.job, pending: st.pending }
      }).catch(() => {})
    }
  }, 6000)
})

onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <section class="rounded-2xl bg-surface border border-white/10 p-5 space-y-4">
    <div class="flex items-center justify-between gap-2 flex-wrap">
      <div class="flex items-center gap-2">
        <FolderSync class="w-5 h-5 text-cyan-400" />
        <h3 class="text-sm font-semibold text-white">2. STRM 自动生成与 Emby 刷新联动</h3>
        <span class="text-[11px] text-slate-400">（独立保存）</span>
      </div>
      <div class="flex items-center gap-2">
        <button type="button" class="action" @click="emit('playback')">
          前往「播放 → 任务管理（{{ taskCount }}）」→
        </button>
        <button type="button" class="action primary" :disabled="busy || !state" @click="saveIntegration">
          <Save class="w-3.5 h-3.5" />保存联动配置
        </button>
      </div>
    </div>

    <p v-if="error" class="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-lg px-3 py-2">{{ error }}</p>

    <template v-if="state">
      <!-- 3-step path mapping diagram -->
      <div class="rounded-xl bg-canvas/70 border border-white/10 p-3.5 space-y-2.5">
        <p class="text-xs font-medium text-slate-200 flex items-center gap-1.5">
          <Link2 class="w-3.5 h-3.5 text-cyan-300" />路径映射关系（三处指向同一个宿主机目录）
        </p>
        <div class="grid grid-cols-1 md:grid-cols-[1fr_auto_1fr_auto_1fr] gap-2 items-center text-xs">
          <div class="rounded-lg bg-surface border border-white/10 p-2.5">
            <div class="text-[11px] text-slate-400">① 宿主机共享目录</div>
            <div class="font-mono text-slate-200 break-all mt-1">{{ state.strm_host_dir || 'STRM_HOST_DIR（默认 ./strm）' }}</div>
          </div>
          <ArrowRight class="w-4 h-4 text-slate-500 hidden md:block" />
          <div class="rounded-lg bg-surface border border-white/10 p-2.5">
            <div class="text-[11px] text-slate-400">② 幕鲸容器输出目录</div>
            <div class="font-mono text-cyan-200 break-all mt-1">{{ state.strm_output }}</div>
          </div>
          <ArrowRight class="w-4 h-4 text-slate-500 hidden md:block" />
          <div class="rounded-lg bg-surface border border-cyan-500/30 p-2.5">
            <label class="text-[11px] text-slate-400 block">③ Emby 容器内 STRM 根路径</label>
            <input v-model.trim="form.mount" @input="dirty = true" placeholder="/media/CineFlow-STRM" class="mt-1 font-mono" />
          </div>
        </div>
      </div>

      <!-- Transfer -> STRM binding -->
      <div class="rounded-xl border border-white/10 bg-canvas/50 p-3.5 space-y-3">
        <div class="flex items-center justify-between gap-2 flex-wrap">
          <b class="text-xs text-white">转存后自动触发 STRM 生成</b>
          <span
            class="text-[11px] px-2 py-0.5 rounded-full"
            :class="
              state.config.transfer_tv_aid
                ? state.config.transfer_binding_ready
                  ? 'bg-emerald-500/15 text-emerald-300'
                  : 'bg-amber-500/15 text-amber-300'
                : 'bg-white/10 text-slate-300'
            "
          >
            {{
              state.config.transfer_tv_aid
                ? state.config.transfer_binding_ready
                  ? '已绑定主存储对应的播放账号'
                  : '主存储 Cookie 已变化，请重新确认'
                : state.config.enabled && !state.config.tv_enabled
                  ? '当前为普通 Cookie 模式'
                  : '未绑定 TV 转存联动'
            }}
          </span>
        </div>

        <p v-if="!state.config.enabled" class="text-xs text-amber-300">
          内置 Quark302 尚未启用；关闭时将走下方可选的 SmartStrm 外部 Webhook。
        </p>

        <div v-if="state.tv_available" class="space-y-2">
          <label class="text-xs text-slate-300 block">
            唯一主存储账号对应的 TV 播放账号
            <select v-model="form.transfer_tv_aid" @change="form.confirm_transfer_account = false; dirty = true" class="mt-1">
              <option value="">不绑定 TV 转存联动（保留原 Cookie 模式）</option>
              <option v-for="a in stores" :key="a.aid" :value="a.aid">
                {{ a.name }}（{{ stateLabel[a.state] || a.state }}）
              </option>
            </select>
          </label>
          <label v-if="form.transfer_tv_aid" class="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
            <input type="checkbox" v-model="form.confirm_transfer_account" @change="dirty = true" />
            我确认选中的播放账号与上方主存储 Cookie 属于同一个夸克账号
          </label>
          <p class="text-[11px] text-slate-400">
            转存成功后只会触发该绑定账号下覆盖转存目录的已启用任务（在「播放 → 任务管理」配置），不会误扫其他播放账号。
          </p>
        </div>
      </div>

      <!-- Emby Auto Refresh -->
      <div class="rounded-xl border border-white/10 bg-canvas/50 p-3.5 space-y-3">
        <div class="flex items-center justify-between gap-2 flex-wrap">
          <b class="text-xs text-white">Emby 媒体库自动刷新（官方全库扫描 API）</b>
          <span class="text-[11px] text-slate-400">
            {{ state.emby_scan?.pending ? '已排队等待防抖通知...' : state.emby_scan?.last_status || '尚未请求扫描' }}
          </span>
        </div>

        <label class="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
          <input type="checkbox" v-model="form.emby_refresh" @change="dirty = true" />
          STRM 新增或更新后自动通知 Emby 扫描媒体库（POST /Library/Refresh）
        </label>

        <div class="grid sm:grid-cols-2 gap-3">
          <label class="text-xs text-slate-300 block">
            真实 Emby 后端地址（非代理端口）
            <input v-model.trim="form.emby" @input="dirty = true" placeholder="http://192.168.1.10:8096" type="url" class="mt-1" />
          </label>
          <label class="text-xs text-slate-300 block">
            Emby API Key
            <input
              v-model.trim="form.emby_key"
              @input="dirty = true"
              type="password"
              autocomplete="new-password"
              :disabled="clearEmbyKey"
              :placeholder="state.config.has_emby_key ? '已保存，留空不修改' : '在 Emby 控制台 → API 密钥创建'"
              class="mt-1"
            />
          </label>
        </div>

        <label v-if="state.config.has_emby_key" class="flex items-center gap-2 text-xs text-slate-400 cursor-pointer">
          <input type="checkbox" v-model="clearEmbyKey" @change="dirty = true" />
          清除已保存的 Emby API Key
        </label>

        <div class="flex flex-wrap items-center gap-2">
          <button type="button" class="action" :disabled="busy || !state.config.has_emby_key" @click="action('emby/scan/check')">
            <PlugZap class="w-3.5 h-3.5" />检测 API Key 与路径匹配
          </button>
          <button type="button" class="action" :disabled="busy || !state.config.emby_refresh" @click="action('emby/scan/refresh')">
            <RefreshCw class="w-3.5 h-3.5" />立即扫描 Emby 媒体库
          </button>
        </div>
        <p class="text-[11px] text-slate-400">
          更换 Emby 后端地址时不会复用旧密钥，需重新填写。每次有新增/变更 STRM 时防抖合并触发一次全库扫描，无新增不重复扫描。
        </p>
      </div>

      <!-- Legacy Cookie manual sync -->
      <details v-if="state.cookie_ready" class="pt-2 border-t border-white/5">
        <summary class="text-xs text-slate-400 cursor-pointer hover:text-cyan-300">
          旧版普通 Cookie 手动同步目录（仅在使用非 TV 模式时使用）
        </summary>
        <div class="mt-3 space-y-2.5">
          <form @submit.prevent="action('sync', { path: manualDir })" class="flex gap-2">
            <input aria-label="夸克目录" v-model.trim="manualDir" required placeholder="输入夸克子目录，如 /影视/电影" />
            <button class="action primary" :disabled="busy || !state.active.length">同步目录</button>
          </form>
          <div class="flex flex-wrap gap-2">
            <button
              type="button"
              v-for="d in directories"
              :key="d"
              class="text-xs text-slate-300 rounded-md bg-white/5 hover:bg-white/10 px-2 py-1 break-all"
              @click="manualDir = d"
            >
              {{ d }}
            </button>
          </div>
          <p class="text-[11px] text-slate-400 break-all">
            {{ state.job.status }} · 待处理 {{ state.pending }} · 扫描 {{ state.job.scanned }} · 写入 {{ state.job.written }} {{ state.job.path }}
          </p>
        </div>
      </details>
    </template>
  </section>
</template>

<style scoped>
.action {
  @apply inline-flex items-center gap-1.5 border border-white/15 bg-white/5 hover:bg-white/10 disabled:opacity-40 rounded-lg px-3 py-1.5 text-xs text-slate-200 whitespace-nowrap transition;
}
.action.primary {
  @apply bg-cyan-500/20 border-cyan-400/50 text-cyan-200 hover:bg-cyan-500/30;
}
input:not([type='checkbox']),
select {
  @apply w-full block border border-white/15 rounded-lg px-3 py-1.5 bg-canvas text-xs text-white outline-none focus:border-cyan-400/60;
}
input[type='checkbox'] {
  @apply accent-cyan-400;
}
</style>
