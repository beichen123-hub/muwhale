<script setup>
import { ref, computed, watch, onUnmounted } from 'vue'
import { X, Search, RefreshCw, Sparkles, FolderOpen, Download, ChevronDown, ChevronRight, FileVideo, Folder, ArrowUpDown } from 'lucide-vue-next'
import { api } from '../api/client'
import { useModalFocus } from '../composables/useModalFocus'

const props = defineProps({
  show: Boolean,
  item: Object,
})
const emit = defineEmits(['close', 'toast'])

const dialogRef = ref(null)
const closeBtnRef = ref(null)

useModalFocus({
  showGetter: () => props.show,
  dialogRef,
  initialFocusRef: closeBtnRef,
  onClose: () => emit('close'),
})

const keyword = ref('')
const saveDir = ref('')
const category = ref('tv')
const season = ref(1)
const loading = ref(false)
const dirLoading = ref(false)
const dirError = ref('')
const dirManuallyEdited = ref(false)
const lastAutoDirSignature = ref('')
const autoSaving = ref(false)
const savingUrl = ref('')
const results = ref([])
const sortBy = ref('default') // 'default' | 'year_desc' | 'year_asc'
const expandedUrl = ref('')

const sortOptions = [
  { id: 'default', label: '智能排序' },
  { id: 'year_desc', label: '年份最新' },
  { id: 'year_asc', label: '年份最早' },
]

function extractSortYear(resItem) {
  const fromYear = String(resItem?.year || '').match(/(?:19[5-9]\d|20[0-3]\d)/)
  if (fromYear) return Number(fromYear[0])
  const fromTitle = String(resItem?.title || '').match(/(?<!\d)(19[5-9]\d|20[0-3]\d)(?!\d)/)
  if (fromTitle) return Number(fromTitle[1])
  const fromDate = String(resItem?.datetime || '').slice(0, 10).match(/(?:19[5-9]\d|20[0-3]\d)/)
  if (fromDate) return Number(fromDate[0])
  return null
}

const sortedResults = computed(() => {
  if (sortBy.value === 'default') return results.value
  const dir = sortBy.value === 'year_desc' ? -1 : 1
  return results.value
    .map((item, idx) => ({ item, idx, year: extractSortYear(item) }))
    .sort((a, b) => {
      if (a.year === null && b.year === null) return a.idx - b.idx
      if (a.year === null) return 1
      if (b.year === null) return -1
      if (a.year !== b.year) return (a.year - b.year) * dir
      const da = String(a.item.datetime || '')
      const db = String(b.item.datetime || '')
      if (da !== db) return db.localeCompare(da)
      return a.idx - b.idx
    })
    .map((x) => x.item)
})
const previewLoading = ref(false)
const previewData = ref(null)
const previewOwnerUrl = ref('')
const selectedFids = ref([])

let dirSeq = 0
let dirEditVersion = 0
let searchSeq = 0
let previewSeq = 0
let dirController = null
let searchController = null
let previewController = null

const isSeasonValid = computed(() => {
  if (category.value === 'movie') return true
  return typeof season.value === 'number' && Number.isInteger(season.value) && season.value >= 1
})

function buildDirSignature() {
  return `${props.item?.title || ''}|${category.value}|${props.item?.year || ''}|${category.value === 'movie' ? 1 : season.value}`
}

const isDirStale = computed(() => {
  if (!isSeasonValid.value) return true
  if (dirManuallyEdited.value) return !saveDir.value.trim()
  return dirLoading.value || !saveDir.value.trim() || lastAutoDirSignature.value !== buildDirSignature()
})

function handleDirInput() {
  dirEditVersion += 1
  dirManuallyEdited.value = true
  dirLoading.value = false
  dirError.value = ''
  cancelDir()
}

function cancelDir() {
  dirSeq += 1
  if (dirController) {
    dirController.abort()
    dirController = null
  }
}

function cancelSearch() {
  searchSeq += 1
  if (searchController) {
    searchController.abort()
    searchController = null
  }
}

function cancelPreview() {
  previewSeq += 1
  if (previewController) {
    previewController.abort()
    previewController = null
  }
  previewLoading.value = false
}

function resetPreviewState() {
  cancelPreview()
  expandedUrl.value = ''
  previewData.value = null
  previewOwnerUrl.value = ''
  selectedFids.value = []
}

function cancelAllRequests() {
  cancelDir()
  cancelSearch()
  cancelPreview()
  loading.value = false
}

onUnmounted(cancelAllRequests)

watch(
  () => [props.show, props.item],
  async ([val, currentItem]) => {
    cancelAllRequests()
    if (!val || !currentItem) {
      dirLoading.value = false
      return
    }
    keyword.value = currentItem.title || ''
    category.value = currentItem.category || (currentItem.media_type === 'movie' ? 'movie' : 'tv')
    season.value = 1
    saveDir.value = ''
    dirManuallyEdited.value = false
    lastAutoDirSignature.value = ''
    dirError.value = ''
    results.value = []
    resetPreviewState()

    await updateSuggestedDir(true)
    if (!props.show || props.item !== currentItem) return
    await doSearch(false)
  }
)

async function updateSuggestedDir(force = false) {
  if (!props.item) return
  if (!isSeasonValid.value) {
    cancelDir()
    lastAutoDirSignature.value = ''
    dirError.value = ''
    dirLoading.value = false
    return
  }
  if (!force && dirManuallyEdited.value) return
  const sig = buildDirSignature()
  if (!force && sig === lastAutoDirSignature.value && saveDir.value.trim()) return

  cancelDir()
  const seq = dirSeq
  const startEditVersion = dirEditVersion
  const controller = new AbortController()
  dirController = controller
  dirLoading.value = true
  dirError.value = ''
  try {
    const s = await api.suggestDir(
      props.item.title,
      category.value,
      props.item.year || '',
      category.value === 'movie' ? 1 : season.value,
      { signal: controller.signal }
    )
    if (
      seq !== dirSeq ||
      !props.show ||
      dirManuallyEdited.value ||
      dirEditVersion !== startEditVersion ||
      buildDirSignature() !== sig
    ) {
      return
    }
    saveDir.value = s.save_dir
    lastAutoDirSignature.value = sig
    dirError.value = ''
  } catch (e) {
    if (e?.name === 'AbortError' || seq !== dirSeq) return
    if (!dirManuallyEdited.value && dirEditVersion === startEditVersion) {
      lastAutoDirSignature.value = ''
      dirError.value = e?.message || '获取推荐目录失败，请重试或手动填写保存目录'
    }
  } finally {
    if (seq === dirSeq) dirLoading.value = false
    if (dirController === controller) dirController = null
  }
}

async function doSearch(refresh = false) {
  const kw = keyword.value.trim()
  if (!kw) return
  cancelSearch()
  resetPreviewState()
  const seq = searchSeq
  const controller = new AbortController()
  searchController = controller
  loading.value = true
  results.value = []
  try {
    const data = await api.searchQuark(kw, refresh, { signal: controller.signal })
    if (seq !== searchSeq || !props.show) return
    results.value = data.items || []
  } catch (e) {
    if (e?.name === 'AbortError' || seq !== searchSeq) return
    emit('toast', { type: 'error', text: `PanSou 搜索失败: ${e.message}` })
  } finally {
    if (seq === searchSeq) {
      loading.value = false
      if (searchController === controller) searchController = null
    }
  }
}

async function handleAutoBest() {
  if (!props.item) return
  if (isDirStale.value) {
    emit('toast', { type: 'info', text: '正在更新推荐目录，请稍候再转存' })
    return
  }
  autoSaving.value = true
  try {
    const isMov = category.value === 'movie'
    const res = await api.autoBestSave({
      title: keyword.value.trim() || props.item.title,
      media_type: isMov ? 'movie' : props.item.media_type || 'tv',
      category: category.value,
      year: props.item.year || '',
      season: isMov ? 1 : season.value,
      save_dir: saveDir.value.trim(),
    })
    emit('toast', { type: 'success', text: res.message || '自动选优转存成功' })
    emit('close')
  } catch (e) {
    emit('toast', { type: 'error', text: e.message })
  } finally {
    autoSaving.value = false
  }
}

async function fetchSharePreview(resItem, pdirFid = '0') {
  cancelPreview()
  const seq = previewSeq
  const controller = new AbortController()
  previewController = controller
  previewLoading.value = true
  previewData.value = null
  previewOwnerUrl.value = ''
  selectedFids.value = []
  try {
    const data = await api.previewShare(
      {
        share_url: resItem.url,
        passcode: resItem.password || '',
        pdir_fid: pdirFid,
      },
      { signal: controller.signal }
    )
    if (seq !== previewSeq || !props.show || expandedUrl.value !== resItem.url) return
    previewData.value = data
    previewOwnerUrl.value = resItem.url
    selectedFids.value = (data.files || []).map((f) => f.fid)
  } catch (e) {
    if (e?.name === 'AbortError' || seq !== previewSeq) return
    emit('toast', { type: 'error', text: `预览失败: ${e.message}` })
  } finally {
    if (seq === previewSeq) {
      previewLoading.value = false
      if (previewController === controller) previewController = null
    }
  }
}

async function togglePreview(resItem) {
  if (expandedUrl.value === resItem.url) {
    resetPreviewState()
    return
  }
  expandedUrl.value = resItem.url
  await fetchSharePreview(resItem, '0')
}

async function openSubFolder(resItem, fid) {
  if (expandedUrl.value !== resItem.url) return
  await fetchSharePreview(resItem, fid)
}

async function handleManualSave(resItem, useSelected = false) {
  if (isDirStale.value) {
    emit('toast', { type: 'info', text: '正在更新推荐目录，请稍候再转存' })
    return
  }
  savingUrl.value = resItem.url
  try {
    const isMov = category.value === 'movie'
    const payload = {
      title: props.item?.title || keyword.value,
      media_type: isMov ? 'movie' : props.item?.media_type || 'tv',
      category: category.value,
      year: props.item?.year || '',
      season: isMov ? 1 : season.value,
      share_url: resItem.url,
      passcode: resItem.password || '',
      save_dir: saveDir.value.trim(),
      trigger_smartstrm: true,
    }
    if (useSelected) {
      if (!previewData.value || previewOwnerUrl.value !== resItem.url || expandedUrl.value !== resItem.url) {
        emit('toast', { type: 'error', text: '预览数据已过期，请重新展开该分享后再转存' })
        return
      }
      const chosen = (previewData.value.files || []).filter((f) => selectedFids.value.includes(f.fid))
      if (chosen.length === 0) {
        emit('toast', { type: 'error', text: '请先勾选要转存的文件' })
        return
      }
      payload.fid_list = chosen.map((f) => f.fid)
      payload.fid_token_list = chosen.map((f) => f.share_fid_token)
      payload.pdir_fid = previewData.value.pdir_fid || '0'
    }
    const res = await api.saveManual(payload)
    emit('toast', { type: 'success', text: res.message || '转存成功' })
    emit('close')
  } catch (e) {
    emit('toast', { type: 'error', text: `转存失败: ${e.message}` })
  } finally {
    savingUrl.value = ''
  }
}

function formatSize(bytes) {
  if (!bytes) return ''
  const gb = bytes / 1024 ** 3
  if (gb >= 1) return `${gb.toFixed(2)} GB`
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`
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
      aria-label="夸克资源检索"
      tabindex="-1"
      class="w-full sm:max-w-3xl h-[90vh] sm:h-auto sm:max-h-[88vh] flex flex-col rounded-t-3xl sm:rounded-2xl bg-surface border-t sm:border border-white/10 shadow-2xl overflow-hidden focus:outline-none"
    >
      <!-- Header -->
      <div class="flex items-center justify-between px-5 py-4 border-b border-white/10">
        <div>
          <h2 class="text-base font-semibold text-white">夸克资源检索 · {{ item?.title }}</h2>
          <p class="text-xs text-slate-400 mt-0.5">由 PanSou 聚合检索，转存后按播放设置同步 STRM</p>
        </div>
        <button
          ref="closeBtnRef"
          type="button"
          aria-label="关闭下载弹窗"
          @click="$emit('close')"
          class="p-1.5 rounded-lg hover:bg-white/10 text-slate-400 hover:text-white focus:outline-none focus:ring-2 focus:ring-cyan-400"
        >
          <X class="w-5 h-5" />
        </button>
      </div>

      <!-- Search + Target Directory Bar -->
      <div class="p-4 space-y-3 bg-panel/60 border-b border-white/5">
        <div class="flex flex-wrap gap-2">
          <div class="flex-1 min-w-[200px] flex items-center gap-2 bg-canvas border border-white/10 rounded-lg px-3 py-2">
            <Search class="w-4 h-4 text-slate-400" />
            <input
              v-model="keyword"
              @keyup.enter="doSearch(false)"
              type="text"
              placeholder="搜索关键词..."
              class="w-full bg-transparent text-sm text-white focus:outline-none"
            />
          </div>
          <button
            @click="doSearch(false)"
            :disabled="loading"
            class="px-3.5 py-2 rounded-lg bg-white/10 hover:bg-white/15 text-sm text-white font-medium transition disabled:opacity-50"
          >
            搜索
          </button>
          <button
            @click="doSearch(true)"
            :disabled="loading"
            title="强制刷新 PanSou 缓存"
            class="px-3 py-2 rounded-lg bg-white/10 hover:bg-white/15 text-slate-200 transition disabled:opacity-50"
          >
            <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': loading }" />
          </button>
          <button
            @click="handleAutoBest"
            :disabled="autoSaving || isDirStale"
            class="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-gradient-to-r from-cyan-500 to-emerald-500 hover:opacity-90 text-slate-950 font-semibold text-sm transition disabled:opacity-50"
          >
            <Sparkles class="w-4 h-4" />
            {{ autoSaving ? '转存中...' : dirLoading ? '更新目录...' : '自动选最优' }}
          </button>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-12 gap-2 items-center">
          <div class="sm:col-span-3 flex gap-2">
            <select
              v-model="category"
              @change="updateSuggestedDir"
              class="w-full bg-canvas border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500"
            >
              <option value="tv">电视剧</option>
              <option value="movie">电影</option>
              <option value="anime">动漫</option>
              <option value="variety">综艺</option>
            </select>
            <input
              v-if="category !== 'movie'"
              v-model.number="season"
              @input="updateSuggestedDir(false)"
              @change="updateSuggestedDir(false)"
              type="number"
              min="1"
              step="1"
              class="w-16 bg-canvas border rounded-lg px-2 py-1.5 text-xs text-slate-200 text-center"
              :class="isSeasonValid ? 'border-white/10' : 'border-rose-500/70'"
              title="季数（≥1整数）"
            />
          </div>
          <div class="sm:col-span-9 flex items-center gap-2 bg-canvas border border-white/10 rounded-lg px-3 py-1.5">
            <FolderOpen class="w-4 h-4 text-cyan-400 shrink-0" />
            <input
              v-model="saveDir"
              @input="handleDirInput"
              type="text"
              placeholder="夸克保存目录，如 /影视/电视剧/剧名/Season 1"
              class="w-full bg-transparent text-xs text-slate-200 focus:outline-none"
            />
          </div>
        </div>
        <div v-if="!isSeasonValid" class="text-[11px] text-rose-400">
          季数必须为大于等于 1 的整数
        </div>
        <div v-if="dirError" class="flex items-center justify-between gap-2 text-[11px] text-amber-300">
          <span>{{ dirError }}</span>
          <button
            type="button"
            @click="dirManuallyEdited = false; updateSuggestedDir(true)"
            class="shrink-0 text-cyan-400 hover:text-cyan-300 underline"
          >
            重试推荐
          </button>
        </div>
      </div>

      <!-- Results List -->
      <div class="flex-1 overflow-y-auto p-4 space-y-2.5">
        <div v-if="loading" class="py-12 text-center text-sm text-slate-400">
          正在通过 PanSou 搜索夸克网盘资源...
        </div>
        <div v-else-if="results.length === 0" class="py-12 text-center text-sm text-slate-400">
          暂未搜索到夸克资源，可尝试缩短关键词或点击刷新按钮。
        </div>

        <template v-else>
          <div class="flex items-center justify-between gap-2 flex-wrap pb-1">
            <span class="text-xs text-slate-400">
              共 <strong class="text-slate-200">{{ results.length }}</strong> 条夸克资源
            </span>
            <div
              class="inline-flex items-center gap-1 p-0.5 rounded-full bg-canvas/80 border border-white/10"
              role="group"
              aria-label="夸克资源排序"
            >
              <span class="pl-2 pr-0.5 text-[11px] text-slate-400 inline-flex items-center gap-1">
                <ArrowUpDown class="w-3 h-3" />
              </span>
              <button
                v-for="opt in sortOptions"
                :key="opt.id"
                type="button"
                @click="sortBy = opt.id"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="
                  sortBy === opt.id
                    ? 'bg-cyan-500 text-slate-950 font-semibold'
                    : 'text-slate-400 hover:text-white'
                "
              >
                {{ opt.label }}
              </button>
            </div>
          </div>

          <div
            v-for="r in sortedResults"
            :key="r.url"
            class="rounded-xl bg-panel/70 border border-white/5 hover:border-white/15 transition overflow-hidden"
          >
          <div class="p-3.5 flex items-start justify-between gap-3">
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-1.5 flex-wrap">
                <button
                  @click="togglePreview(r)"
                  class="text-slate-400 hover:text-cyan-400 transition shrink-0"
                  title="展开查看分享内文件"
                >
                  <ChevronDown v-if="expandedUrl === r.url" class="w-4 h-4" />
                  <ChevronRight v-else class="w-4 h-4" />
                </button>
                <span class="text-sm font-medium text-slate-100 break-all">{{ r.title }}</span>
              </div>
              <div class="mt-1.5 flex items-center gap-1.5 flex-wrap pl-5">
                <span
                  v-if="r.year"
                  class="px-1.5 py-0.5 rounded text-[10px] font-medium bg-indigo-500/20 text-indigo-300 border border-indigo-500/30"
                >
                  {{ r.year }}
                </span>
                <span
                  v-for="tag in r.tags"
                  :key="tag"
                  class="px-1.5 py-0.5 rounded text-[10px] font-medium bg-cyan-500/15 text-cyan-300 border border-cyan-500/20"
                >
                  {{ tag }}
                </span>
                <span v-if="r.frame_hint" class="px-1.5 py-0.5 rounded text-[11px] bg-amber-400/10 text-amber-300" title="按资源名称识别，实际帧率以播放信息为准">
                  {{ r.frame_hint }} · 高解码负载
                </span>
                <span v-if="r.password" class="text-[11px] text-amber-300">提取码: {{ r.password }}</span>
                <span v-if="r.datetime" class="text-[11px] text-slate-500">{{ r.datetime }}</span>
                <a
                  :href="r.url"
                  target="_blank"
                  class="text-[11px] text-slate-400 hover:text-cyan-400 underline"
                >
                  原链
                </a>
              </div>
            </div>

            <div class="flex items-center gap-2 shrink-0">
              <button
                @click="togglePreview(r)"
                class="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-xs text-slate-300 transition"
              >
                预览
              </button>
              <button
                @click="handleManualSave(r, false)"
                :disabled="savingUrl === r.url || isDirStale"
                class="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-medium text-xs transition disabled:opacity-50"
              >
                <Download class="w-3.5 h-3.5" />
                {{ savingUrl === r.url ? '转存中' : '整包转存' }}
              </button>
            </div>
          </div>

          <!-- Expanded file list -->
          <div v-if="expandedUrl === r.url" class="border-t border-white/5 bg-canvas/70 px-4 py-3">
            <div v-if="previewLoading" class="text-xs text-slate-400 py-3">正在读取夸克分享目录...</div>
            <div v-else-if="previewData?.files?.length">
              <div class="flex items-center justify-between mb-2">
                <span class="text-xs text-slate-400">
                  共 {{ previewData.files.length }} 项（已选 {{ selectedFids.length }} 项）
                </span>
                <button
                  @click="handleManualSave(r, true)"
                  :disabled="savingUrl === r.url || selectedFids.length === 0 || isDirStale"
                  class="px-3 py-1 rounded-md bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-medium text-xs disabled:opacity-40"
                >
                  仅转存选中项
                </button>
              </div>
              <div class="max-h-52 overflow-y-auto space-y-1">
                <label
                  v-for="f in previewData.files"
                  :key="f.fid"
                  class="flex items-center justify-between gap-2 px-2 py-1.5 rounded hover:bg-white/5 text-xs cursor-pointer"
                >
                  <div class="flex items-center gap-2 min-w-0">
                    <input
                      type="checkbox"
                      :value="f.fid"
                      v-model="selectedFids"
                      class="rounded border-slate-600 bg-slate-800 text-cyan-500"
                    />
                    <Folder v-if="f.dir" class="w-3.5 h-3.5 text-amber-400 shrink-0" />
                    <FileVideo v-else class="w-3.5 h-3.5 text-cyan-400 shrink-0" />
                    <span
                      class="truncate text-slate-200"
                      :class="{ 'hover:text-cyan-300 underline': f.dir }"
                      @click.prevent="f.dir && openSubFolder(r, f.fid)"
                    >
                      {{ f.file_name }}
                    </span>
                  </div>
                  <div class="flex items-center gap-2 shrink-0 text-[11px] text-slate-500">
                    <span v-if="f.frame_hint" class="text-amber-300">{{ f.frame_hint }}</span>
                    <span v-if="f.episode" class="text-emerald-400">E{{ String(f.episode).padStart(2, '0') }}</span>
                    <span>{{ formatSize(f.size) }}</span>
                  </div>
                </label>
              </div>
            </div>
            <div v-else class="text-xs text-slate-500 py-2">目录为空或无法读取。</div>
          </div>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
