<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { Play, Trash2, FolderOpen, Clock, Power, RefreshCw, Link2, AlertTriangle } from 'lucide-vue-next'
import { api } from '../api/client'

const emit = defineEmits(['toast', 'changed'])

const subs = ref([])
const conflictIds = ref(new Set())
const conflictCheckFailed = ref(false)
const loading = ref(false)
const runningId = ref(null)

let subsSeq = 0
let conflictSeq = 0
let subsController = null
let conflictController = null

function cancelAll() {
  subsSeq += 1
  conflictSeq += 1
  if (subsController) {
    subsController.abort()
    subsController = null
  }
  if (conflictController) {
    conflictController.abort()
    conflictController = null
  }
}

async function refreshConflicts() {
  const seq = ++conflictSeq
  if (conflictController) conflictController.abort()
  const controller = new AbortController()
  conflictController = controller
  try {
    const conf = await api.getSubscriptionConflicts({ signal: controller.signal })
    if (seq !== conflictSeq) return
    const ids = new Set()
    if (conf?.has_conflicts && conf?.conflicts) {
      for (const group of Object.values(conf.conflicts)) {
        for (const item of group || []) {
          for (const id of item.ids || []) ids.add(id)
        }
      }
    }
    conflictIds.value = ids
    conflictCheckFailed.value = false
  } catch (e) {
    if (e?.name === 'AbortError' || seq !== conflictSeq) return
    // Preserve last known conflictIds and surface a warning banner
    conflictCheckFailed.value = true
  } finally {
    if (conflictController === controller) conflictController = null
  }
}

async function loadSubs() {
  const seq = ++subsSeq
  if (subsController) subsController.abort()
  const controller = new AbortController()
  subsController = controller
  loading.value = true
  try {
    const res = await api.listSubscriptions({ signal: controller.signal })
    if (seq !== subsSeq) return
    subs.value = res.items || []
    emit('changed', subs.value)
    await refreshConflicts()
  } catch (e) {
    if (e?.name === 'AbortError' || seq !== subsSeq) return
    emit('toast', { type: 'error', text: e.message })
  } finally {
    if (seq === subsSeq) {
      loading.value = false
      if (subsController === controller) subsController = null
    }
  }
}

onUnmounted(cancelAll)

async function runNow(sub) {
  runningId.value = sub.id
  try {
    const res = await api.runSubscription(sub.id)
    emit('toast', {
      type: res.ok ? 'success' : 'error',
      text: `${sub.title}: ${res.message}`,
    })
    await loadSubs()
  } catch (e) {
    emit('toast', { type: 'error', text: e.message })
  } finally {
    runningId.value = null
  }
}

async function toggleEnabled(sub) {
  try {
    await api.updateSubscription(sub.id, { enabled: !sub.enabled })
    await loadSubs()
  } catch (e) {
    emit('toast', { type: 'error', text: e.message })
  }
}

async function removeSub(sub) {
  if (!confirm(`确定取消订阅《${sub.title}》吗？`)) return
  try {
    await api.deleteSubscription(sub.id)
    emit('toast', { type: 'success', text: `已删除订阅：${sub.title}` })
    await loadSubs()
  } catch (e) {
    emit('toast', { type: 'error', text: e.message })
  }
}

defineExpose({ loadSubs })
onMounted(loadSubs)
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between">
      <div>
        <h2 class="text-lg font-semibold text-white">追剧自动订阅</h2>
        <p class="text-xs text-slate-400 mt-0.5">
          到点自动检查绑定链接或调用 PanSou 搜索夸克新集数 → 增量转存 → 触发 SmartStrm 生成 .strm
        </p>
      </div>
      <button
        @click="loadSubs"
        class="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface hover:bg-panel border border-white/10 text-xs text-slate-200"
      >
        <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
        刷新
      </button>
    </div>

    <div
      v-if="conflictCheckFailed"
      class="flex items-center justify-between gap-3 rounded-xl bg-amber-500/10 border border-amber-500/30 px-4 py-2.5 text-xs text-amber-200"
    >
      <span class="flex items-center gap-2">
        <AlertTriangle class="w-4 h-4 text-amber-400 shrink-0" />
        <span>
          冲突状态暂时无法确认{{ conflictIds.size > 0 ? '，当前保留上次检测标记（状态可能已过期）' : '，请稍后重试' }}
        </span>
      </span>
      <button
        type="button"
        @click="refreshConflicts"
        class="shrink-0 px-2.5 py-1 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-100 font-medium"
      >
        重试检测
      </button>
    </div>

    <div v-if="subs.length === 0 && !loading" class="rounded-2xl bg-surface border border-white/5 p-12 text-center text-sm text-slate-400">
      还没有任何订阅。去「发现海报墙」挑一部想追的剧点击「订阅」吧！
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div
        v-for="s in subs"
        :key="s.id"
        class="flex gap-4 p-4 rounded-2xl bg-surface border transition"
        :class="s.enabled ? 'border-white/10' : 'border-white/5 opacity-60'"
      >
        <img
          v-if="s.poster_url"
          :src="s.poster_url"
          :alt="s.title"
          class="w-20 h-28 rounded-xl object-cover shrink-0 bg-slate-900"
        />
        <div
          v-else
          class="w-20 h-28 rounded-xl bg-slate-900 shrink-0 flex items-center justify-center text-xs text-slate-500 text-center p-2"
        >
          {{ s.title }}
        </div>

        <div class="flex-1 min-w-0 flex flex-col justify-between">
          <div>
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <h3 class="text-base font-semibold text-white truncate flex items-center gap-1.5">
                  <span class="truncate">{{ s.title }}</span>
                  <span v-if="s.media_type !== 'movie'" class="text-xs font-normal text-cyan-400 shrink-0">
                    S{{ String(s.season).padStart(2, '0') }}
                  </span>
                  <span
                    v-if="conflictIds.has(s.id)"
                    class="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-medium bg-amber-500/20 text-amber-300 border border-amber-500/30 shrink-0"
                    title="存在历史重复冲突，请暂停或删除重复项"
                  >
                    <AlertTriangle class="w-3 h-3" /> 冲突待处理
                  </span>
                </h3>
                <div class="mt-1 flex items-center gap-3 text-[11px] text-slate-400 flex-wrap">
                  <span class="flex items-center gap-1">
                    <Clock class="w-3 h-3" />
                    Cron: {{ s.schedule_cron }}
                  </span>
                  <span class="text-emerald-400">
                    已存 {{ s.saved_episodes?.length || 0 }} 集
                    <template v-if="s.total_episodes"> / {{ s.total_episodes }} 集</template>
                  </span>
                </div>
              </div>

              <div class="flex items-center gap-1.5 shrink-0">
                <button
                  @click="runNow(s)"
                  :disabled="runningId === s.id"
                  title="立即检查更新"
                  class="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 text-cyan-300 text-xs font-medium transition disabled:opacity-50"
                >
                  <Play class="w-3.5 h-3.5" :class="{ 'animate-pulse': runningId === s.id }" />
                  {{ runningId === s.id ? '检查中' : '立即检查' }}
                </button>
                <button
                  @click="toggleEnabled(s)"
                  :title="s.enabled ? '暂停订阅' : '启用订阅'"
                  class="p-1.5 rounded-lg bg-white/5 hover:bg-white/10 transition"
                  :class="s.enabled ? 'text-emerald-400' : 'text-slate-500'"
                >
                  <Power class="w-4 h-4" />
                </button>
                <button
                  @click="removeSub(s)"
                  title="删除订阅"
                  class="p-1.5 rounded-lg bg-white/5 hover:bg-rose-500/20 text-slate-400 hover:text-rose-400 transition"
                >
                  <Trash2 class="w-4 h-4" />
                </button>
              </div>
            </div>

            <div class="mt-2 space-y-1 text-xs text-slate-400">
              <div class="flex items-center gap-1.5 truncate">
                <FolderOpen class="w-3.5 h-3.5 text-slate-500 shrink-0" />
                <span class="truncate">{{ s.save_dir }}</span>
              </div>
              <div v-if="s.bound_share_url" class="flex items-center gap-1.5 truncate">
                <Link2 class="w-3.5 h-3.5 text-slate-500 shrink-0" />
                <a :href="s.bound_share_url" target="_blank" class="truncate hover:text-cyan-400">
                  {{ s.bound_share_url }}
                </a>
              </div>
            </div>
          </div>

          <div class="mt-2 pt-2 border-t border-white/5 flex items-center justify-between text-[11px] text-slate-500">
            <span class="truncate max-w-[70%]">{{ s.last_result || '等待首次调度执行' }}</span>
            <span class="shrink-0">{{ s.last_checked_at || '' }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
