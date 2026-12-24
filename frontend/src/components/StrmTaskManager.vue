<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { Play, Pencil, FileText, Trash2, Plus, RefreshCw } from 'lucide-vue-next'
import { api } from '../api/client'

const props = defineProps({
  tvAvailable: { type: Boolean, default: false },
  tvEnabled: { type: Boolean, default: false },
})
const emit = defineEmits(['toast', 'go-accounts', 'go-policy'])

const stores = ref([])
const tasks = ref([])
const busy = ref(false)
const error = ref('')
const editor = ref(null)
const listing = ref(null)
const detailTask = ref(null)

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
const label = (aid) => stores.value.find((s) => s.aid === aid)?.name || aid
const fmt = (t) => (t ? new Date(t * 1000).toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }).replace(/\//g, '-') : '—')

let timer

async function load() {
  const [s, t] = await Promise.all([api.storageList(), api.taskList()])
  stores.value = s.items
  tasks.value = t.items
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

function runAll() {
  run(async () => {
    const r = await api.taskRunAll()
    await load()
    toast(r.message || '已触发全部启用任务')
  })
}

function startNew() {
  const usable = stores.value.filter((s) => s.has_cookie || (s.type === 'quark_tv' && s.state === 'ready' && props.tvEnabled))
  const targetStore = usable.find((s) => s.state === 'ready') || usable[0]
  if (!targetStore) {
    toast('请先在「存储管理」配置至少一个夸克 Cookie + 移动端参数账号', 'error')
    emit('go-accounts')
    return
  }
  run(async () => {
    editor.value = {
      name: '',
      aid: targetStore.aid,
      remote: '',
      target: '',
      daily: '00:00',
      enabled: true,
      run_now: true,
    }
    listing.value = await api.storageFolders(targetStore.aid, '/')
  })
}

function changeAccount() {
  if (!editor.value || editor.value.id) return
  editor.value.remote = ''
  editor.value.target = ''
  run(async () => {
    listing.value = await api.storageFolders(editor.value.aid, '/')
  })
}

function browse(path, page = 1) {
  run(async () => {
    listing.value = await api.storageFolders(editor.value.aid, path, page)
  })
}

function pickCurrent() {
  if (!listing.value || listing.value.path === '/') return
  const r = listing.value.path
  const e = editor.value
  e.remote = r
  if (!e.name) e.name = r.split('/').pop()
  const store = stores.value.find((s) => s.aid === e.aid)
  const name = store?.name || '网盘'
  const prefix = e.aid === 'cineflow' ? '' : e.aid === 'quarktv' ? 'QuarkTV' : name.replace(/[\\/:*?"<>|]/g, '_')
  e.target = (prefix ? prefix + r : r.replace(/^\/+/, ''))
}

function editTask(t) {
  editor.value = { ...t, enabled: Boolean(t.enabled), run_now: false }
  listing.value = null
  detailTask.value = null
}

function saveTask() {
  run(async () => {
    const e = editor.value
    await api.taskSave(
      {
        name: e.name,
        aid: e.aid,
        remote: e.remote,
        target: e.target,
        daily: e.daily,
        enabled: e.enabled,
        run_now: e.run_now,
      },
      e.id || ''
    )
    editor.value = null
    listing.value = null
    await load()
    toast(e.id ? '任务已更新' : e.enabled && e.run_now ? '任务已添加并加入同步队列' : '任务已添加')
  })
}

function runTask(t) {
  run(async () => {
    await api.taskRun(t.id)
    await load()
    toast(`已加入同步队列：${t.name}`)
  })
}

function delTask(t) {
  if (!window.confirm(`删除任务「${t.name}」？已生成的 STRM 和网盘文件均会保留。`)) return
  run(async () => {
    await api.taskDelete(t.id)
    if (detailTask.value?.id === t.id) detailTask.value = null
    await load()
    toast('任务已删除')
  })
}

function showDetail(t) {
  detailTask.value = detailTask.value?.id === t.id ? null : t
}

onMounted(() => {
  run(load)
  timer = setInterval(() => {
    if (!busy.value && !document.hidden) {
      api.taskList().then((r) => (tasks.value = r.items)).catch(() => {})
    }
  }, 4000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <section class="rounded-2xl bg-surface border border-white/10 p-5 sm:p-6 space-y-5">
    <!-- SmartStrm-style Task Management Header -->
    <div class="flex items-center justify-between gap-3 flex-wrap">
      <div>
        <h2 class="text-base font-semibold text-white">任务管理</h2>
        <p class="text-xs text-slate-400 mt-0.5">按播放账号和网盘目录管理定时 STRM 同步任务，新增/更新后自动通知 Emby 刷新。</p>
      </div>
      <div class="flex items-center gap-2 flex-wrap">
        <button
          type="button"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-white/15 bg-white/5 hover:bg-white/10 text-xs text-slate-200 disabled:opacity-40 transition"
          :disabled="busy"
          @click="run(load)"
        >
          <RefreshCw class="w-3.5 h-3.5" />刷新
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-xs disabled:opacity-40 transition shadow-sm"
          :disabled="busy || !tasks.some((t) => t.enabled)"
          @click="runAll"
        >
          <Play class="w-3.5 h-3.5 fill-current" />运行所有
        </button>
        <button
          type="button"
          class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white font-semibold text-xs disabled:opacity-40 transition shadow-sm"
          :disabled="busy"
          @click="startNew"
        >
          <Plus class="w-3.5 h-3.5" />添加任务
        </button>
      </div>
    </div>

    <p v-if="error" class="rounded-xl bg-rose-500/10 border border-rose-500/30 px-3.5 py-2 text-xs text-rose-300">{{ error }}</p>

    <!-- Task Editor Panel -->
    <div v-if="editor" class="rounded-xl border border-cyan-500/35 bg-canvas/80 p-4 space-y-3.5">
      <div class="flex items-center justify-between gap-2 flex-wrap">
        <h3 class="text-sm font-semibold text-white">{{ editor.id ? '编辑任务' : '添加任务' }}</h3>
        <label v-if="!editor.id" class="flex items-center gap-2 text-xs text-slate-300">
          存储账号
          <select v-model="editor.aid" @change="changeAccount" class="input-sm w-auto min-w-[170px]">
            <option v-for="s in stores" :key="s.aid" :value="s.aid">
              {{ s.name }}（{{ stateLabel[s.state] || s.state }}）
            </option>
          </select>
        </label>
      </div>

      <div v-if="listing && !editor.id" class="rounded-lg bg-surface border border-white/10 p-3 space-y-2.5">
        <div class="flex flex-wrap items-center gap-2">
          <button type="button" class="chip" @click="browse('/')" :disabled="busy">根目录</button>
          <button
            type="button"
            class="chip"
            @click="browse(listing.path.split('/').slice(0, -1).join('/') || '/')"
            :disabled="busy || listing.path === '/'"
          >
            上一级
          </button>
          <span class="text-xs font-mono text-cyan-200 break-all">{{ listing.path }}</span>
          <button
            type="button"
            class="ml-auto chip border-cyan-400/50 bg-cyan-500/20 text-cyan-200"
            :disabled="listing.path === '/'"
            @click="pickCurrent"
          >
            选择当前目录
          </button>
        </div>
        <div class="flex flex-wrap gap-2">
          <button
            type="button"
            v-for="d in listing.folders"
            :key="d.path"
            class="chip"
            @click="browse(d.path)"
            :disabled="busy"
          >
            📁 {{ d.name }}
          </button>
          <span v-if="!listing.folders.length" class="text-xs text-slate-400">没有子目录</span>
        </div>
        <div v-if="listing.page > 1 || listing.more" class="flex gap-2">
          <button type="button" v-if="listing.page > 1" class="chip" @click="browse(listing.path, listing.page - 1)">上一页</button>
          <button type="button" v-if="listing.more" class="chip" @click="browse(listing.path, listing.page + 1)">下一页</button>
        </div>
      </div>

      <form @submit.prevent="saveTask" class="grid sm:grid-cols-2 gap-3">
        <label class="field">
          <span>任务名</span>
          <input v-model.trim="editor.name" required maxlength="80" placeholder="例如：tv / movie" class="input-sm" />
        </label>
        <label class="field">
          <span>路径（网盘源目录）</span>
          <input :value="editor.remote || '请从上方目录选择'" readonly class="input-sm opacity-80 font-mono" />
        </label>
        <label class="field">
          <span>STRM 输出相对目录</span>
          <input
            v-model.trim="editor.target"
            :readonly="Boolean(editor.id)"
            required
            placeholder="例如：QuarkTV/电视剧"
            class="input-sm font-mono"
          />
        </label>
        <label class="field">
          <span>定时（每日执行时间）</span>
          <input v-model="editor.daily" type="time" required class="input-sm" />
        </label>
        <div class="flex flex-wrap items-center gap-4 text-xs text-slate-300">
          <label class="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" v-model="editor.enabled" class="accent-cyan-400" />启用定时
          </label>
          <label v-if="!editor.id && editor.enabled" class="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" v-model="editor.run_now" class="accent-cyan-400" />创建后立即执行
          </label>
        </div>
        <div class="flex items-center justify-end gap-2">
          <button type="button" class="chip" @click="editor = null; listing = null">取消</button>
          <button
            class="px-4 py-2 rounded-lg bg-cyan-400 hover:bg-cyan-300 text-slate-950 font-semibold text-xs disabled:opacity-40 transition"
            :disabled="busy || !editor.remote"
          >
            保存任务
          </button>
        </div>
      </form>
    </div>

    <!-- Clean SmartStrm-style Table -->
    <div class="overflow-x-auto">
      <table class="w-full text-sm text-left min-w-[700px]">
        <thead>
          <tr class="border-b border-white/15 text-xs font-semibold text-slate-300">
            <th class="py-3 pr-3">任务名</th>
            <th class="py-3 px-3">存储</th>
            <th class="py-3 px-3">路径</th>
            <th class="py-3 px-3">定时</th>
            <th class="py-3 px-3">下次运行</th>
            <th class="py-3 pl-3 text-right w-44">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="t in tasks"
            :key="t.id"
            class="border-b border-white/10 hover:bg-white/[0.02] transition text-xs"
          >
            <td class="py-3.5 pr-3 font-medium text-white">
              <div class="flex items-center gap-2">
                <span>{{ t.name }}</span>
                <span
                  v-if="t.running"
                  class="px-1.5 py-0.5 rounded bg-cyan-500/20 text-cyan-300 text-[10px]"
                >
                  运行中
                </span>
                <span
                  v-else-if="t.requested"
                  class="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 text-[10px]"
                >
                  排队中
                </span>
              </div>
            </td>
            <td class="py-3.5 px-3 text-slate-200">{{ label(t.aid) }}</td>
            <td class="py-3.5 px-3 font-mono text-slate-300 break-all max-w-[240px]">{{ t.remote }}</td>
            <td class="py-3.5 px-3 font-mono text-slate-300">
              {{ t.enabled ? `每日 ${t.daily}` : '已停用' }}
            </td>
            <td class="py-3.5 px-3 tabular-nums text-slate-300">
              {{ t.enabled ? fmt(t.next_due) : '—' }}
            </td>
            <td class="py-3.5 pl-3">
              <div class="flex items-center justify-end gap-2">
                <button
                  type="button"
                  title="立即运行"
                  class="icon-btn text-cyan-300 border-cyan-400/40 hover:bg-cyan-500/15"
                  :disabled="busy || t.running"
                  @click="runTask(t)"
                >
                  <Play class="w-3.5 h-3.5 fill-current" />
                </button>
                <button
                  type="button"
                  title="编辑任务"
                  class="icon-btn text-slate-300 border-white/20 hover:bg-white/10"
                  :disabled="busy || t.running"
                  @click="editTask(t)"
                >
                  <Pencil class="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  title="查看运行结果与输出路径"
                  class="icon-btn text-emerald-300 border-emerald-400/40 hover:bg-emerald-500/15"
                  @click="showDetail(t)"
                >
                  <FileText class="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  title="删除任务（保留已生成文件）"
                  class="icon-btn text-rose-300 border-rose-400/40 hover:bg-rose-500/15"
                  :disabled="busy || t.running"
                  @click="delTask(t)"
                >
                  <Trash2 class="w-3.5 h-3.5" />
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>

      <div v-if="!tasks.length" class="py-12 text-center space-y-2">
        <p class="text-sm text-slate-300">暂无 STRM 同步任务</p>
        <p class="text-xs text-slate-400">
          在「存储管理」配置夸克 Cookie + 移动端参数账号后，点击右上角「+ 添加任务」即可按目录创建定时任务。
        </p>
      </div>
    </div>

    <!-- Inline Task Detail / Log Drawer -->
    <div v-if="detailTask" class="rounded-xl bg-canvas/80 border border-white/10 p-4 text-xs space-y-1.5">
      <div class="flex items-center justify-between">
        <b class="text-white">任务详情 · {{ detailTask.name }}</b>
        <button type="button" class="text-slate-400 hover:text-white" @click="detailTask = null">关闭</button>
      </div>
      <div class="text-slate-300 font-mono">网盘源路径：{{ detailTask.remote }}</div>
      <div class="text-slate-300 font-mono">STRM 输出路径：{{ detailTask.target }}</div>
      <div class="text-slate-300">上次运行：{{ fmt(detailTask.last_run) }}</div>
      <div class="text-cyan-200">上次结果：{{ detailTask.running ? '运行中' : detailTask.requested ? '排队中' : detailTask.last_status || '尚未运行' }}</div>
    </div>
  </section>
</template>

<style scoped>
.icon-btn {
  @apply w-8 h-8 rounded-full border inline-flex items-center justify-center transition disabled:opacity-35;
}
.chip {
  @apply inline-flex items-center gap-1 rounded-lg border border-white/15 bg-white/5 hover:bg-white/10 px-2.5 py-1.5 text-xs text-slate-200 disabled:opacity-40 transition;
}
.field {
  @apply grid gap-1 text-xs text-slate-300;
}
.input-sm {
  @apply w-full rounded-lg border border-white/15 bg-surface px-3 py-2 text-xs text-white outline-none focus:border-cyan-400/60;
}
</style>
