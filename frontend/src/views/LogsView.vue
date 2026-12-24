<script setup>
import { ref, onMounted } from 'vue'
import { RefreshCw, CheckCircle2, XCircle, MinusCircle } from 'lucide-vue-next'
import { api } from '../api/client'

const logs = ref([])
const loading = ref(false)

async function loadLogs() {
  loading.value = true
  try {
    const res = await api.listLogs(100)
    logs.value = res.items || []
  } finally {
    loading.value = false
  }
}

const actionLabels = {
  manual_save: '手动转存',
  auto_best_save: '一键选优',
  subscribe_save: '订阅追更',
  subscribe_check: '定时检查',
}

onMounted(loadLogs)
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between">
      <div>
        <h2 class="text-lg font-semibold text-white">转存与调度日志</h2>
        <p class="text-xs text-slate-400 mt-0.5">转存、追更与 STRM 任务提交记录。实际写入结果见「播放」。</p>
      </div>
      <button
        @click="loadLogs"
        class="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-surface hover:bg-panel border border-white/10 text-xs text-slate-200"
      >
        <RefreshCw class="w-3.5 h-3.5" :class="{ 'animate-spin': loading }" />
        刷新
      </button>
    </div>

    <div class="rounded-2xl bg-surface border border-white/10 overflow-hidden">
      <div class="overflow-x-auto">
        <table class="w-full text-left text-xs">
          <thead class="bg-panel/80 text-slate-400 border-b border-white/10">
            <tr>
              <th class="px-4 py-3 font-medium">时间</th>
              <th class="px-4 py-3 font-medium">影视</th>
              <th class="px-4 py-3 font-medium">类型</th>
              <th class="px-4 py-3 font-medium">状态</th>
              <th class="px-4 py-3 font-medium">STRM 同步</th>
              <th class="px-4 py-3 font-medium">详情</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-white/5">
            <tr v-if="logs.length === 0">
              <td colspan="6" class="px-4 py-10 text-center text-slate-500">暂无执行记录</td>
            </tr>
            <tr v-for="l in logs" :key="l.id" class="hover:bg-white/[0.02]">
              <td class="px-4 py-3 text-slate-400 whitespace-nowrap">{{ l.created_at }}</td>
              <td class="px-4 py-3 text-slate-100 font-medium whitespace-nowrap">{{ l.title }}</td>
              <td class="px-4 py-3 whitespace-nowrap">
                <span class="px-2 py-0.5 rounded bg-white/5 text-slate-300">
                  {{ actionLabels[l.action] || l.action }}
                </span>
              </td>
              <td class="px-4 py-3 whitespace-nowrap">
                <span v-if="l.status === 'success'" class="inline-flex items-center gap-1 text-emerald-400">
                  <CheckCircle2 class="w-3.5 h-3.5" /> 成功
                </span>
                <span v-else-if="l.status === 'error'" class="inline-flex items-center gap-1 text-rose-400">
                  <XCircle class="w-3.5 h-3.5" /> 失败
                </span>
                <span v-else class="inline-flex items-center gap-1 text-slate-400">
                  <MinusCircle class="w-3.5 h-3.5" /> 跳过
                </span>
              </td>
              <td class="px-4 py-3 whitespace-nowrap">
                <span v-if="l.quark302_queued" class="text-emerald-300 whitespace-nowrap">内置已入队</span>
                <span
                  v-else-if="l.smartstrm_triggered"
                  class="px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-300"
                >
                  SmartStrm
                </span>
                <span v-else class="text-slate-500">-</span>
              </td>
              <td class="px-4 py-3 text-slate-300 max-w-md truncate" :title="l.message">{{ l.message }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
