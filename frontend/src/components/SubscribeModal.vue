<script setup>
import { ref, computed, watch, nextTick, onUnmounted } from 'vue'
import { X, BellPlus, RotateCcw } from 'lucide-vue-next'
import { api } from '../api/client'
import { useModalFocus } from '../composables/useModalFocus'

const props = defineProps({
  show: Boolean,
  item: Object,
})
const emit = defineEmits(['close', 'created', 'toast'])

const dialogRef = ref(null)
const closeBtnRef = ref(null)
const saveDirInputRef = ref(null)

const form = ref({
  title: '',
  category: 'tv',
  media_type: 'tv',
  year: '',
  season: 1,
  total_episodes: 0,
  quality_prefer: '4K,2160P,1080P',
  save_dir: '',
  bound_share_url: '',
  bound_share_pwd: '',
  schedule_cron: '0 */4 * * *',
  next_air_date: '',
  run_immediately: true,
})

const isMovie = computed(() => form.value.media_type === 'movie' || form.value.category === 'movie')
const isSeasonValid = computed(() => {
  if (isMovie.value) return true
  const s = form.value.season
  return typeof s === 'number' && Number.isInteger(s) && s >= 1
})
const submitting = ref(false)
const dirLoading = ref(false)
const dirError = ref('')
const dirManuallyEdited = ref(false)
const lastAutoSignature = ref('')
let formSeq = 0
let dirReqSeq = 0
let dirEditVersion = 0
let dirController = null
let enrichController = null

const isDirStale = computed(() => {
  if (!isSeasonValid.value) return true
  if (dirManuallyEdited.value) return !form.value.save_dir.trim()
  return dirLoading.value || !form.value.save_dir.trim() || lastAutoSignature.value !== buildDirSignature()
})

const cronPresets = [
  { label: '每 2 小时检查', value: '0 */2 * * *' },
  { label: '每 4 小时检查（推荐）', value: '0 */4 * * *' },
  { label: '每 6 小时检查', value: '0 */6 * * *' },
  { label: '每天 21:00 检查', value: '0 21 * * *' },
  { label: '每天 22:30 检查', value: '30 22 * * *' },
]

function buildDirSignature() {
  return `${form.value.title.trim()}|${form.value.category}|${String(form.value.year || '').trim()}|${form.value.season}`
}

function cancelAsync() {
  formSeq += 1
  if (dirController) {
    dirController.abort()
    dirController = null
  }
  if (enrichController) {
    enrichController.abort()
    enrichController = null
  }
}

useModalFocus({
  showGetter: () => props.show,
  dialogRef,
  initialFocusRef: closeBtnRef,
  onClose: () => emit('close'),
})

onUnmounted(cancelAsync)

watch(
  () => [props.show, props.item],
  async ([val, currentItem]) => {
    cancelAsync()
    if (!val || !currentItem) return
    const seq = formSeq
    const cat = currentItem.category || (currentItem.media_type === 'movie' ? 'movie' : 'tv')

    dirManuallyEdited.value = false
    lastAutoSignature.value = ''
    dirError.value = ''
    form.value = {
      title: currentItem.title || '',
      category: cat,
      media_type: currentItem.media_type || 'tv',
      year: currentItem.year || '',
      season: 1,
      total_episodes: 0,
      quality_prefer: '4K,2160P,1080P',
      save_dir: '',
      bound_share_url: '',
      bound_share_pwd: '',
      schedule_cron: '0 */4 * * *',
      next_air_date: '',
      run_immediately: true,
    }

    await refreshDir(true, seq)
    if (seq !== formSeq || !props.show) return

    // Silently enrich with TMDB metadata, guarded by seq and manual-dir flag
    const ec = new AbortController()
    enrichController = ec
    try {
      const enriched = await api.enrichMedia(
        currentItem.title,
        form.value.media_type,
        currentItem.tmdb_id,
        { signal: ec.signal }
      )
      if (seq !== formSeq || !props.show) return
      if (enriched?.info) {
        let dirFieldsChanged = false
        if (enriched.info.year && !form.value.year) {
          form.value.year = enriched.info.year
          dirFieldsChanged = true
        }
        if (enriched.info.number_of_episodes && !form.value.total_episodes) {
          form.value.total_episodes = enriched.info.number_of_episodes
        }
        if (enriched.info.next_air_date) {
          form.value.next_air_date = enriched.info.next_air_date
        }
        if (dirFieldsChanged && !dirManuallyEdited.value) {
          await refreshDir(false, seq)
        }
      }
    } catch {
      // Ignore abort or network failure for optional enrichment
    } finally {
      if (enrichController === ec) enrichController = null
    }
  }
)

async function refreshDir(force = false, expectedSeq = formSeq) {
  if (!isSeasonValid.value) {
    lastAutoSignature.value = ''
    dirError.value = ''
    if (dirController) {
      dirController.abort()
      dirController = null
    }
    dirLoading.value = false
    return
  }
  if (!force && dirManuallyEdited.value) return
  const sig = buildDirSignature()
  if (!force && sig === lastAutoSignature.value && form.value.save_dir) return

  if (dirController) dirController.abort()
  const myDirSeq = ++dirReqSeq
  const startEditVersion = dirEditVersion
  const dc = new AbortController()
  dirController = dc
  dirLoading.value = true
  dirError.value = ''

  try {
    const s = await api.suggestDir(
      form.value.title,
      form.value.category,
      form.value.year,
      isMovie.value ? 1 : form.value.season,
      { signal: dc.signal }
    )
    if (
      expectedSeq !== formSeq ||
      myDirSeq !== dirReqSeq ||
      !props.show ||
      dirManuallyEdited.value ||
      dirEditVersion !== startEditVersion ||
      buildDirSignature() !== sig
    ) {
      return
    }
    form.value.save_dir = s.save_dir
    lastAutoSignature.value = sig
    dirError.value = ''
  } catch (e) {
    if (e?.name === 'AbortError' || expectedSeq !== formSeq || myDirSeq !== dirReqSeq) return
    if (!dirManuallyEdited.value && dirEditVersion === startEditVersion) {
      lastAutoSignature.value = ''
      dirError.value = e?.message || '获取推荐目录失败，请重试或手动输入保存目录'
    }
  } finally {
    if (myDirSeq === dirReqSeq) dirLoading.value = false
    if (dirController === dc) dirController = null
  }
}

function handleDirInput() {
  dirEditVersion += 1
  dirManuallyEdited.value = true
  dirLoading.value = false
  dirError.value = ''
  if (dirController) {
    dirController.abort()
    dirController = null
  }
}

async function restoreSuggestedDir() {
  dirManuallyEdited.value = false
  lastAutoSignature.value = ''
  dirError.value = ''
  await nextTick()
  saveDirInputRef.value?.focus()
  await refreshDir(true, formSeq)
}

async function submit() {
  if (!form.value.title.trim() || submitting.value) return
  if (!isSeasonValid.value) {
    emit('toast', { type: 'error', text: '季数必须为大于等于 1 的整数' })
    return
  }
  if (isDirStale.value) {
    emit('toast', { type: 'info', text: dirError.value || '正在更新推荐目录，请稍候或手动填写保存目录' })
    return
  }
  submitting.value = true
  try {
    await api.createSubscription({
      ...form.value,
      media_type: isMovie.value ? 'movie' : form.value.media_type,
      season: isMovie.value ? 1 : form.value.season,
      total_episodes: isMovie.value ? 0 : form.value.total_episodes,
      poster_url: props.item?.poster || '',
      douban_id: props.item?.douban_id || '',
      tmdb_id: props.item?.tmdb_id ?? null,
    })
    emit('toast', { type: 'success', text: `已添加订阅：${form.value.title}` })
    emit('created')
    emit('close')
  } catch (e) {
    emit('toast', { type: 'error', text: `添加订阅失败: ${e.message}` })
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div
    v-if="show"
    class="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/75 backdrop-blur-sm sm:p-4"
    @click.self="$emit('close')"
  >
    <div
      ref="dialogRef"
      role="dialog"
      aria-modal="true"
      aria-label="添加自动追更订阅"
      tabindex="-1"
      class="w-full sm:max-w-lg max-h-[90vh] flex flex-col rounded-t-3xl sm:rounded-2xl bg-surface border-t sm:border border-white/10 shadow-2xl overflow-hidden focus:outline-none"
    >
      <div class="flex items-center justify-between px-5 py-4 border-b border-white/10">
        <div class="flex items-center gap-2">
          <BellPlus class="w-5 h-5 text-cyan-400" />
          <h2 class="text-base font-semibold text-white">添加自动追更订阅</h2>
        </div>
        <button
          ref="closeBtnRef"
          type="button"
          aria-label="关闭订阅弹窗"
          @click="$emit('close')"
          class="p-1.5 rounded-lg hover:bg-white/10 text-slate-400 hover:text-white focus:outline-none focus:ring-2 focus:ring-cyan-400"
        >
          <X class="w-5 h-5" />
        </button>
      </div>

      <div class="p-5 space-y-4 max-h-[75vh] overflow-y-auto">
        <div class="grid grid-cols-3 gap-3">
          <div class="col-span-2">
            <label class="block text-xs text-slate-400 mb-1">影视名称</label>
            <input
              v-model="form.title"
              @blur="refreshDir(false)"
              class="w-full rounded-lg bg-canvas border border-white/10 px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500"
            />
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">年份</label>
            <input
              v-model="form.year"
              @blur="refreshDir(false)"
              placeholder="如 2026"
              class="w-full rounded-lg bg-canvas border border-white/10 px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500"
            />
          </div>
        </div>

        <div class="grid gap-3" :class="isMovie ? 'grid-cols-1' : 'grid-cols-3'">
          <div>
            <label class="block text-xs text-slate-400 mb-1">分类目录</label>
            <select
              v-model="form.category"
              @change="refreshDir(false)"
              class="w-full rounded-lg bg-canvas border border-white/10 px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500"
            >
              <option value="tv">电视剧</option>
              <option value="movie">电影</option>
              <option value="anime">动漫</option>
              <option value="variety">综艺</option>
            </select>
          </div>
          <div v-if="!isMovie">
            <label class="block text-xs text-slate-400 mb-1">订阅季数</label>
            <input
              v-model.number="form.season"
              @input="refreshDir(false)"
              @change="refreshDir(false)"
              type="number"
              min="1"
              step="1"
              class="w-full rounded-lg bg-canvas border px-3 py-2 text-sm text-white focus:outline-none"
              :class="isSeasonValid ? 'border-white/10 focus:border-cyan-500' : 'border-rose-500/70 focus:border-rose-400'"
            />
            <p v-if="!isSeasonValid" class="mt-1 text-[11px] text-rose-400">请输入 ≥ 1 的整数</p>
          </div>
          <div v-if="!isMovie">
            <label class="block text-xs text-slate-400 mb-1">总集数(选填)</label>
            <input
              v-model.number="form.total_episodes"
              type="number"
              min="0"
              class="w-full rounded-lg bg-canvas border border-white/10 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>

        <div>
          <div class="flex items-center justify-between mb-1">
            <label class="text-xs text-slate-400">夸克保存目录（自动建目录，按设置同步 STRM）</label>
            <button
              v-if="dirManuallyEdited"
              type="button"
              @click="restoreSuggestedDir"
              class="inline-flex items-center gap-1 text-[11px] text-cyan-400 hover:text-cyan-300"
            >
              <RotateCcw class="w-3 h-3" />
              恢复推荐目录
            </button>
          </div>
          <input
            ref="saveDirInputRef"
            v-model="form.save_dir"
            @input="handleDirInput"
            placeholder="自动获取或手动输入夸克目录，如 /电视剧/剧名/Season 1"
            class="w-full rounded-lg bg-canvas border border-white/10 px-3 py-2 text-sm text-cyan-200 focus:outline-none focus:border-cyan-500"
          />
          <div v-if="dirError" class="mt-1.5 flex items-center justify-between gap-2 text-[11px] text-amber-300">
            <span>{{ dirError }}</span>
            <button
              type="button"
              @click="refreshDir(true, formSeq)"
              class="shrink-0 text-cyan-400 hover:text-cyan-300 underline"
            >
              重试推荐
            </button>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="block text-xs text-slate-400 mb-1">定时检查频率 (Cron)</label>
            <select
              v-model="form.schedule_cron"
              class="w-full rounded-lg bg-canvas border border-white/10 px-3 py-2 text-sm text-white"
            >
              <option v-for="p in cronPresets" :key="p.value" :value="p.value">{{ p.label }}</option>
            </select>
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">画质优先关键词</label>
            <input
              v-model="form.quality_prefer"
              placeholder="4K,2160P,1080P"
              class="w-full rounded-lg bg-canvas border border-white/10 px-3 py-2 text-sm text-white"
            />
            <p class="mt-1 text-[11px] text-slate-400">自动搜索默认降低高帧率和插帧资源的优先级。填写 60FPS 或 120FPS 可取消降权。已绑定的链接优先。</p>
          </div>
        </div>

        <div>
          <label class="block text-xs text-slate-400 mb-1">
            绑定固定夸克分享链接（可选，留空则到点自动用 PanSou 搜索）
          </label>
          <div class="grid grid-cols-4 gap-2">
            <input
              v-model="form.bound_share_url"
              placeholder="https://pan.quark.cn/s/..."
              class="col-span-3 rounded-lg bg-canvas border border-white/10 px-3 py-2 text-xs text-white"
            />
            <input
              v-model="form.bound_share_pwd"
              placeholder="提取码"
              class="col-span-1 rounded-lg bg-canvas border border-white/10 px-3 py-2 text-xs text-white"
            />
          </div>
        </div>

        <label class="flex items-center gap-2 text-xs text-slate-300 cursor-pointer pt-1">
          <input type="checkbox" v-model="form.run_immediately" class="rounded bg-canvas border-slate-600 text-cyan-500" />
          创建后立即后台执行一次 PanSou 搜索并转存
        </label>
      </div>

      <div class="flex items-center justify-end gap-2 px-5 py-3.5 border-t border-white/10 bg-panel/50">
        <button type="button" @click="$emit('close')" class="px-4 py-2 rounded-lg text-sm text-slate-300 hover:bg-white/10">
          取消
        </button>
        <button
          type="button"
          @click="submit"
          :disabled="submitting || isDirStale"
          class="px-5 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-sm transition disabled:opacity-50"
        >
          {{ submitting ? '保存中...' : dirLoading ? '更新目录中...' : '确认订阅' }}
        </button>
      </div>
    </div>
  </div>
</template>
