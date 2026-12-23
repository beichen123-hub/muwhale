<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { Search, Flame, Loader2, RefreshCw, Download, BellPlus, Play, Star, ChevronLeft, ChevronRight, ArrowUpDown, Calendar, ChevronDown } from 'lucide-vue-next'
import { api } from '../api/client'
import { isMediaSubscribed } from '../utils/subscriptionMatch'
import MediaCard from '../components/MediaCard.vue'

const props = defineProps({
  subscriptions: { type: Array, default: () => [] },
})
const emit = defineEmits(['select', 'download', 'subscribe', 'toast', 'go-settings'])

const boards = [
  { id: 'realtime_hot', label: '🔥 实时热榜' },
  { id: 'tv_hot', label: '近期热剧' },
  { id: 'tv_cn', label: '国产新剧' },
  { id: 'tv_us', label: '美剧' },
  { id: 'tv_kr', label: '韩剧' },
  { id: 'tv_jp', label: '日剧' },
  { id: 'anime', label: '动漫' },
  { id: 'variety', label: '综艺' },
  { id: 'movie_showing', label: '院线热映' },
  { id: 'movie_hot', label: '热门电影' },
  { id: 'movie_foreign', label: '国外电影' },
  { id: 'tmdb_tv_trending', label: 'TMDB 热播' },
  { id: 'tmdb_tv_on_air', label: 'TMDB 连载' },
]

const currentYear = Math.max(new Date().getFullYear(), 2026)
const allYears = Array.from({ length: currentYear - 2000 + 1 }, (_, i) => currentYear - i)
const selectedYear = ref(null) // null = 全部年份, or 2000..2026
const showAllYears = ref(false)
const quickYears = computed(() => allYears.slice(0, 10))
const activeBoardLabel = computed(() => boards.find((b) => b.id === activeBoard.value)?.label || '榜单')

const activeBoard = ref('realtime_hot')
const searchQuery = ref('')
const submittedQuery = ref('')
const isSearching = ref(false)
const loading = ref(false)
const loadingMore = ref(false)
const searchError = ref('')
const page = ref(1)
const items = ref([])
const sortBy = ref('default') // 'default' | 'year_desc' | 'year_asc'
const needTmdbKey = ref(false)
const heroIndex = ref(0)

const sortOptions = [
  { id: 'default', label: '默认' },
  { id: 'year_desc', label: '年份最新' },
  { id: 'year_asc', label: '年份最早' },
]

function parseYear(val) {
  const m = String(val || '').match(/(?:19[5-9]\d|20[0-3]\d)/)
  return m ? Number(m[0]) : null
}

const displayedItems = computed(() => {
  if (sortBy.value === 'default') return items.value
  const dir = sortBy.value === 'year_desc' ? -1 : 1
  return items.value
    .map((item, idx) => ({ item, idx, year: parseYear(item.year) }))
    .sort((a, b) => {
      if (a.year === null && b.year === null) return a.idx - b.idx
      if (a.year === null) return 1
      if (b.year === null) return -1
      if (a.year !== b.year) return (a.year - b.year) * dir
      return a.idx - b.idx
    })
    .map((x) => x.item)
})

let requestSeq = 0
let activeController = null
let loadMoreController = null

function cancelInFlightRequests() {
  if (activeController) {
    activeController.abort()
    activeController = null
  }
  if (loadMoreController) {
    loadMoreController.abort()
    loadMoreController = null
  }
  loadingMore.value = false
}

function dedupeItems(list) {
  const seen = new Set()
  const out = []
  for (const it of list || []) {
    const key = it?.id || `${it?.media_type || ''}:${it?.title || ''}:${it?.year || ''}`
    if (seen.has(key)) continue
    seen.add(key)
    out.push(it)
  }
  return out
}

function isSubscribed(item) {
  return isMediaSubscribed(item, props.subscriptions)
}

const heroItems = computed(() => items.value.slice(0, 5))
const currentHero = computed(() => heroItems.value[heroIndex.value] || null)
const heroPaused = ref(false)
let heroTimer = null

function startHeroTimer() {
  stopHeroTimer()
  heroTimer = setInterval(() => {
    if (!heroPaused.value && !isSearching.value && heroItems.value.length > 1) {
      nextHero()
    }
  }, 6000)
}

function stopHeroTimer() {
  if (heroTimer) {
    clearInterval(heroTimer)
    heroTimer = null
  }
}

function prevHero() {
  if (!heroItems.value.length) return
  heroIndex.value = (heroIndex.value - 1 + heroItems.value.length) % heroItems.value.length
}

function nextHero() {
  if (!heroItems.value.length) return
  heroIndex.value = (heroIndex.value + 1) % heroItems.value.length
}

async function loadBoard(boardId, yearVal = selectedYear.value) {
  cancelInFlightRequests()
  const seq = ++requestSeq
  const controller = new AbortController()
  activeController = controller

  activeBoard.value = boardId
  selectedYear.value = yearVal
  isSearching.value = false
  submittedQuery.value = ''
  searchError.value = ''
  needTmdbKey.value = false
  page.value = 1
  heroIndex.value = 0
  items.value = []
  loading.value = true

  try {
    const res = await api.getBoard(boardId, 1, { signal: controller.signal }, yearVal)
    if (seq !== requestSeq) return
    if (res.need_tmdb_key) {
      needTmdbKey.value = true
      items.value = []
    } else {
      items.value = dedupeItems(res.items || [])
    }
  } catch (e) {
    if (e?.name === 'AbortError' || seq !== requestSeq) return
    emit('toast', { type: 'error', text: e.message })
  } finally {
    if (seq === requestSeq) {
      loading.value = false
      if (activeController === controller) activeController = null
    }
  }
}

function selectYear(yr) {
  if (yr === selectedYear.value && !isSearching.value) return
  loadBoard(activeBoard.value, yr)
}

async function handleSearch() {
  const q = searchQuery.value.trim()
  if (!q) {
    loadBoard(activeBoard.value)
    return
  }
  cancelInFlightRequests()
  const seq = ++requestSeq
  const controller = new AbortController()
  activeController = controller

  isSearching.value = true
  submittedQuery.value = q
  searchError.value = ''
  needTmdbKey.value = false
  items.value = []
  loading.value = true

  try {
    const res = await api.searchPosters(q, { signal: controller.signal })
    if (seq !== requestSeq) return
    items.value = dedupeItems(res.items || [])
  } catch (e) {
    if (e?.name === 'AbortError' || seq !== requestSeq) return
    searchError.value = e.message || '搜索失败'
    items.value = []
    emit('toast', { type: 'error', text: `搜索失败: ${e.message}` })
  } finally {
    if (seq === requestSeq) {
      loading.value = false
      if (activeController === controller) activeController = null
    }
  }
}

async function loadMore() {
  if (loading.value || loadingMore.value || isSearching.value) return
  const seq = requestSeq
  const targetBoard = activeBoard.value
  const targetYear = selectedYear.value
  const targetPage = page.value + 1

  if (loadMoreController) loadMoreController.abort()
  const controller = new AbortController()
  loadMoreController = controller
  loadingMore.value = true

  try {
    const res = await api.getBoard(targetBoard, targetPage, { signal: controller.signal }, targetYear)
    if (
      seq !== requestSeq ||
      isSearching.value ||
      activeBoard.value !== targetBoard ||
      selectedYear.value !== targetYear
    ) {
      return
    }
    const nextItems = res.items || []
    if (nextItems.length > 0) {
      items.value = dedupeItems([...items.value, ...nextItems])
      page.value = targetPage
    } else {
      emit('toast', { type: 'info', text: '没有更多影片了' })
    }
  } catch (e) {
    if (e?.name === 'AbortError' || seq !== requestSeq) return
    emit('toast', { type: 'error', text: `加载更多失败: ${e.message}` })
  } finally {
    if (seq === requestSeq && loadMoreController === controller) {
      loadingMore.value = false
      loadMoreController = null
    }
  }
}

function directPanSouDownload() {
  const q = submittedQuery.value.trim() || searchQuery.value.trim()
  if (!q) return
  emit('download', {
    title: q,
    media_type: 'tv',
    category: 'tv',
    year: '',
    poster: '',
  })
}

onMounted(() => {
  loadBoard('realtime_hot')
  startHeroTimer()
})
onUnmounted(() => {
  stopHeroTimer()
  cancelInFlightRequests()
})
</script>

<template>
  <div class="space-y-6">
    <!-- Top search + scrollable pill tabs -->
    <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
      <div class="flex items-center gap-1.5 overflow-x-auto no-scrollbar py-0.5">
        <button
          v-for="b in boards"
          :key="b.id"
          @click="loadBoard(b.id)"
          class="px-3.5 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition-all border"
          :class="
            !isSearching && activeBoard === b.id
              ? 'bg-gradient-to-r from-indigo-500 to-cyan-500 text-white border-transparent shadow-md shadow-indigo-500/25'
              : 'bg-surface/70 text-slate-300 border-white/[0.07] hover:border-white/20 hover:text-white'
          "
        >
          {{ b.label }}
        </button>
      </div>

      <div class="flex items-center gap-2 shrink-0">
        <div class="flex items-center gap-2 bg-surface/80 backdrop-blur-md border border-white/10 focus-within:border-indigo-400 focus-within:ring-2 focus-within:ring-indigo-500/20 rounded-full px-3.5 py-2 w-full lg:w-72 transition">
          <Search class="w-4 h-4 text-slate-400 shrink-0" />
          <input
            v-model="searchQuery"
            @keyup.enter="handleSearch"
            type="text"
            placeholder="搜索剧名 / 电影名..."
            class="w-full bg-transparent text-xs sm:text-sm text-white placeholder-slate-500 focus:outline-none"
          />
        </div>
        <button
          @click="handleSearch"
          class="px-4 py-2 rounded-full bg-white/10 hover:bg-white/15 border border-white/10 text-white font-medium text-xs sm:text-sm transition shrink-0"
        >
          搜索
        </button>
      </div>
    </div>

    <!-- Year Filter Bar (2000 - 2026) -->
    <div
      v-if="!isSearching"
      class="rounded-2xl bg-surface/55 border border-white/[0.06] px-3 py-2.5 space-y-2"
    >
      <div class="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
        <span class="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400 shrink-0 pr-1">
          <Calendar class="w-3.5 h-3.5 text-cyan-400" />
          年份
        </span>
        <button
          type="button"
          @click="selectYear(null)"
          class="px-2.5 py-1 rounded-full text-[11px] font-medium whitespace-nowrap transition shrink-0 border"
          :class="
            selectedYear === null
              ? 'bg-cyan-500/20 text-cyan-200 border-cyan-400/40'
              : 'bg-white/[0.04] text-slate-300 border-transparent hover:bg-white/10 hover:text-white'
          "
        >
          全部
        </button>
        <button
          v-for="yr in (showAllYears ? [] : quickYears)"
          :key="yr"
          type="button"
          @click="selectYear(yr)"
          class="px-2.5 py-1 rounded-full text-[11px] font-medium whitespace-nowrap transition shrink-0 border"
          :class="
            selectedYear === yr
              ? 'bg-gradient-to-r from-indigo-500 to-cyan-500 text-white border-transparent shadow-sm shadow-indigo-500/25'
              : 'bg-white/[0.04] text-slate-300 border-transparent hover:bg-white/10 hover:text-white'
          "
        >
          {{ yr }}
        </button>
        <span
          v-if="!showAllYears && selectedYear !== null && !quickYears.includes(selectedYear)"
          class="px-2.5 py-1 rounded-full text-[11px] font-medium whitespace-nowrap shrink-0 bg-gradient-to-r from-indigo-500 to-cyan-500 text-white shadow-sm shadow-indigo-500/25"
        >
          {{ selectedYear }}
        </span>
        <button
          type="button"
          @click="showAllYears = !showAllYears"
          class="ml-auto inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] text-cyan-300 hover:text-cyan-200 bg-white/[0.04] hover:bg-white/10 border border-white/10 whitespace-nowrap shrink-0 transition"
        >
          <span>{{ showAllYears ? '收起年份' : `更多年份 (2000-${currentYear})` }}</span>
          <ChevronDown class="w-3.5 h-3.5 transition-transform" :class="{ 'rotate-180': showAllYears }" />
        </button>
      </div>

      <div v-if="showAllYears" class="flex flex-wrap gap-1.5 pt-1 border-t border-white/[0.06]">
        <button
          v-for="yr in allYears"
          :key="yr"
          type="button"
          @click="selectYear(yr)"
          class="px-2.5 py-1 rounded-lg text-[11px] font-medium transition border min-w-[52px]"
          :class="
            selectedYear === yr
              ? 'bg-gradient-to-r from-indigo-500 to-cyan-500 text-white border-transparent shadow-sm shadow-indigo-500/25'
              : 'bg-white/[0.04] text-slate-300 border-white/[0.05] hover:bg-white/10 hover:text-white'
          "
        >
          {{ yr }}
        </button>
      </div>
    </div>

    <!-- Visual-first Cinematic Hero Carousel -->
    <div
      v-if="!isSearching && !loading && currentHero"
      @mouseenter="heroPaused = true"
      @mouseleave="heroPaused = false"
      class="group relative h-[240px] sm:h-[340px] md:h-[380px] overflow-hidden rounded-3xl bg-slate-950 border border-white/10 shadow-2xl shadow-black/60 cursor-pointer"
      @click="$emit('select', currentHero)"
    >
      <!-- Full-bleed crisp visual artwork -->
      <img
        v-if="currentHero.backdrop"
        :src="currentHero.backdrop"
        :alt="currentHero.title"
        class="absolute inset-0 w-full h-full object-cover object-center transition-transform duration-700 group-hover:scale-[1.03]"
      />
      <template v-else-if="currentHero.poster">
        <!-- Soft ambient fill on left + crisp large poster gallery on right -->
        <img
          :src="currentHero.poster"
          alt=""
          class="absolute inset-0 w-full h-full object-cover opacity-35 blur-2xl scale-110"
        />
        <div class="absolute inset-y-0 right-0 w-[68%] sm:w-[60%] overflow-hidden">
          <img
            :src="currentHero.poster"
            :alt="currentHero.title"
            class="w-full h-full object-cover object-[center_22%] transition-transform duration-700 group-hover:scale-[1.03]"
          />
          <div class="absolute inset-0 bg-gradient-to-r from-[#070b14] via-[#070b14]/35 to-transparent" />
        </div>
      </template>

      <!-- Clean bottom & left cinema scrim so minimal text pops without hiding artwork -->
      <div class="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#070b14]/95 via-[#070b14]/25 to-transparent" />
      <div class="pointer-events-none absolute inset-0 bg-gradient-to-r from-[#070b14]/85 via-[#070b14]/25 to-transparent" />

      <!-- Top-left minimal rating badge -->
      <div class="absolute top-4 left-4 sm:top-5 sm:left-6 flex items-center gap-2">
        <span
          v-if="currentHero.rating"
          class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-bold bg-black/55 backdrop-blur-md border border-white/15 text-amber-300"
        >
          <Star class="w-3.5 h-3.5 fill-amber-400" />
          {{ currentHero.rating }}
        </span>
        <span
          v-if="currentHero.year"
          class="px-2.5 py-1 rounded-full text-xs font-medium bg-black/45 backdrop-blur-md border border-white/10 text-slate-200"
        >
          {{ currentHero.year }}
        </span>
      </div>

      <!-- Minimal Bottom-Left Title + Actions -->
      <div class="absolute inset-x-0 bottom-0 p-4 sm:p-7 flex items-end justify-between gap-4">
        <div class="min-w-0 space-y-2.5 sm:space-y-3 max-w-xl">
          <h2 class="text-xl sm:text-3xl md:text-4xl font-extrabold text-white tracking-tight drop-shadow-lg line-clamp-1">
            {{ currentHero.title }}
          </h2>

          <div class="flex items-center gap-2 sm:gap-2.5" @click.stop>
            <button
              @click="$emit('select', currentHero)"
              class="flex items-center gap-1.5 px-4 sm:px-5 py-2 sm:py-2.5 rounded-full bg-white text-slate-950 hover:bg-slate-100 font-semibold text-xs sm:text-sm shadow-lg transition"
            >
              <Play class="w-3.5 h-3.5 fill-slate-950" />
              详情
            </button>
            <button
              @click="$emit('download', currentHero)"
              class="flex items-center gap-1.5 px-4 sm:px-5 py-2 sm:py-2.5 rounded-full bg-white/15 hover:bg-white/25 border border-white/20 text-white font-medium text-xs sm:text-sm backdrop-blur-md transition"
            >
              <Download class="w-3.5 h-3.5 text-cyan-300" />
              下载
            </button>
            <button
              @click="$emit('subscribe', currentHero)"
              title="订阅追更"
              class="flex items-center justify-center w-9 h-9 sm:w-10 sm:h-10 rounded-full bg-white/15 hover:bg-white/25 border border-white/20 text-emerald-300 backdrop-blur-md transition"
            >
              <BellPlus class="w-4 h-4" />
            </button>
          </div>
        </div>

        <!-- Bottom-right indicators + arrows -->
        <div v-if="heroItems.length > 1" class="flex items-center gap-2 shrink-0" @click.stop>
          <div class="hidden sm:flex items-center gap-1.5 mr-1">
            <button
              v-for="(h, idx) in heroItems"
              :key="h.id"
              @click="heroIndex = idx"
              class="h-1.5 rounded-full transition-all"
              :class="idx === heroIndex ? 'w-6 bg-white' : 'w-1.5 bg-white/35 hover:bg-white/60'"
            />
          </div>
          <button
            @click="prevHero"
            class="p-1.5 sm:p-2 rounded-full bg-black/45 hover:bg-black/70 border border-white/15 text-white backdrop-blur-md transition"
          >
            <ChevronLeft class="w-4 h-4" />
          </button>
          <button
            @click="nextHero"
            class="p-1.5 sm:p-2 rounded-full bg-black/45 hover:bg-black/70 border border-white/15 text-white backdrop-blur-md transition"
          >
            <ChevronRight class="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>

    <!-- Search banner -->
    <div
      v-if="isSearching"
      class="flex items-center justify-between rounded-2xl bg-surface/80 border border-white/10 px-4 py-3 text-xs text-slate-300 gap-3"
    >
      <span v-if="loading">
        正在搜索 “<strong class="text-white">{{ submittedQuery }}</strong>”...
      </span>
      <span v-else-if="searchError" class="text-rose-300">
        搜索 “<strong class="text-white">{{ submittedQuery }}</strong>” 失败：{{ searchError }}
      </span>
      <span v-else>
        “<strong class="text-white">{{ submittedQuery }}</strong>” 的匹配结果（共 {{ items.length }} 条）
      </span>
      <div class="flex items-center gap-3 shrink-0">
        <button @click="directPanSouDownload" class="text-cyan-400 hover:text-cyan-300 font-medium">
          直接用 PanSou 搜夸克 →
        </button>
        <button @click="searchQuery = ''; loadBoard(activeBoard)" class="text-slate-400 hover:text-white">
          返回榜单
        </button>
      </div>
    </div>

    <!-- Need TMDB key hint -->
    <div
      v-if="needTmdbKey"
      class="rounded-3xl bg-surface/80 border border-white/10 p-10 text-center space-y-3"
    >
      <Flame class="w-8 h-8 text-amber-400 mx-auto" />
      <p class="text-sm text-slate-200">TMDB 榜单需要先填写免费的 TMDB API Key</p>
      <button
        @click="$emit('go-settings')"
        class="px-4 py-2 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white font-semibold text-xs"
      >
        前往后台设置
      </button>
    </div>

    <!-- Loading skeleton -->
    <div v-else-if="loading" class="grid grid-cols-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2.5 sm:gap-4">
      <div
        v-for="n in 12"
        :key="n"
        class="aspect-[2/3] rounded-2xl bg-surface/70 animate-pulse border border-white/5"
      />
    </div>

    <!-- Poster Grid -->
    <div v-else-if="items.length > 0" class="space-y-3.5">
      <div class="flex items-center justify-between gap-3 flex-wrap">
        <div class="flex items-center gap-2 text-xs text-slate-400">
          <span>
            <template v-if="!isSearching">
              <strong class="text-slate-200">{{ activeBoardLabel }}</strong>
              <template v-if="selectedYear"> · <strong class="text-cyan-300">{{ selectedYear }} 年</strong></template>
              ·
            </template>
            共 <strong class="text-slate-200">{{ items.length }}</strong> 部资源
          </span>
          <button
            v-if="!isSearching && selectedYear !== null"
            type="button"
            @click="selectYear(null)"
            class="px-2 py-0.5 rounded-full text-[10px] bg-white/5 hover:bg-white/15 text-slate-300 hover:text-white border border-white/10 transition"
          >
            清除年份
          </button>
        </div>
        <div
          class="inline-flex items-center gap-1 p-1 rounded-full bg-surface/80 border border-white/[0.08]"
          role="group"
          aria-label="资源排序"
        >
          <span class="pl-2 pr-1 text-[11px] text-slate-400 inline-flex items-center gap-1">
            <ArrowUpDown class="w-3 h-3" />
            <span class="hidden sm:inline">排序</span>
          </span>
          <button
            v-for="opt in sortOptions"
            :key="opt.id"
            type="button"
            @click="sortBy = opt.id"
            class="px-2.5 sm:px-3 py-1 rounded-full text-[11px] font-medium transition-all"
            :class="
              sortBy === opt.id
                ? 'bg-gradient-to-r from-indigo-500 to-cyan-500 text-white shadow shadow-indigo-500/20'
                : 'text-slate-400 hover:text-white hover:bg-white/5'
            "
          >
            {{ opt.label }}
          </button>
        </div>
      </div>

      <div class="grid grid-cols-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2.5 sm:gap-4">
        <MediaCard
          v-for="it in displayedItems"
          :key="it.id"
          :item="it"
          :subscribed="isSubscribed(it)"
          @select="$emit('select', $event)"
          @download="$emit('download', $event)"
          @subscribe="$emit('subscribe', $event)"
        />
      </div>

      <div v-if="!isSearching" class="mt-7 flex justify-center">
        <button
          @click="loadMore"
          :disabled="loadingMore"
          class="flex items-center gap-2 px-6 py-2.5 rounded-full bg-surface/80 hover:bg-panel border border-white/10 text-xs sm:text-sm text-slate-200 transition disabled:opacity-50"
        >
          <Loader2 v-if="loadingMore" class="w-4 h-4 animate-spin" />
          <RefreshCw v-else class="w-4 h-4" />
          {{ loadingMore ? '加载中...' : '加载更多影片' }}
        </button>
      </div>
    </div>

    <div v-else class="rounded-3xl bg-surface/70 border border-white/5 p-12 text-center text-sm text-slate-400">
      暂无数据，可以试试右上角直接搜索或切换其他榜单。
    </div>
  </div>
</template>
