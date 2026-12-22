<script setup>
import { ref, watch, onUnmounted } from 'vue'
import { X, Download, BellPlus, Star, Calendar, Globe, Users, Loader2, ExternalLink } from 'lucide-vue-next'
import { api } from '../api/client'
import { useModalFocus } from '../composables/useModalFocus'

const props = defineProps({
  show: Boolean,
  item: Object,
  subscribed: Boolean,
})
const emit = defineEmits(['close', 'download', 'subscribe', 'manage-sub'])

const loading = ref(false)
const detail = ref(null)
const detailForKey = ref('')
const dialogRef = ref(null)
const closeBtnRef = ref(null)

let detailSeq = 0
let detailController = null

function getItemKey(it) {
  if (!it) return ''
  return String(it.id || `${it.media_type || 'tv'}:${it.tmdb_id || ''}:${it.douban_id || ''}:${it.title || ''}`)
}

function cancelDetailRequest() {
  detailSeq += 1
  if (detailController) {
    detailController.abort()
    detailController = null
  }
}

useModalFocus({
  showGetter: () => props.show,
  dialogRef,
  initialFocusRef: closeBtnRef,
  onClose: () => emit('close'),
})

onUnmounted(cancelDetailRequest)

watch(
  () => [props.show, props.item],
  async ([val, currentItem]) => {
    cancelDetailRequest()
    if (!val || !currentItem) {
      loading.value = false
      return
    }
    const seq = detailSeq
    const expectedKey = getItemKey(currentItem)
    const controller = new AbortController()
    detailController = controller

    detailForKey.value = expectedKey
    detail.value = {
      title: currentItem.title,
      original_title: currentItem.original_title || '',
      media_type: currentItem.media_type || 'tv',
      year: currentItem.year || '',
      poster: currentItem.poster || '',
      backdrop: currentItem.backdrop || '',
      overview: currentItem.overview || '',
      genres: [],
      countries: [],
      directors: [],
      actors: [],
      episodes_count: 0,
      episodes_info: currentItem.episodes_info || '',
      ratings: {
        douban: currentItem.source === 'douban' ? currentItem.rating || '' : '',
        tmdb: currentItem.source === 'tmdb' ? currentItem.rating || '' : '',
        imdb: '',
        rt_critics: '',
        rt_audience: '',
      },
    }
    loading.value = true
    try {
      const res = await api.getMediaDetail(currentItem, { signal: controller.signal })
      if (seq !== detailSeq || !props.show || getItemKey(props.item) !== expectedKey) return
      if (res?.detail) {
        detailForKey.value = expectedKey
        detail.value = res.detail
      }
    } catch (e) {
      if (e?.name === 'AbortError' || seq !== detailSeq) return
    } finally {
      if (seq === detailSeq) {
        loading.value = false
        if (detailController === controller) detailController = null
      }
    }
  }
)

function mergedItem() {
  const currentKey = getItemKey(props.item)
  if (!detail.value || detailForKey.value !== currentKey) {
    return { ...props.item }
  }
  return {
    ...props.item,
    title: detail.value.title || props.item?.title,
    year: detail.value.year || props.item?.year || '',
    poster: detail.value.poster || props.item?.poster || '',
    douban_id: detail.value.douban_id || props.item?.douban_id || '',
    tmdb_id: detail.value.tmdb_id ?? props.item?.tmdb_id ?? null,
  }
}

function formatVotes(n) {
  if (!n) return ''
  if (n >= 10000) return `${(n / 10000).toFixed(1)}万人评`
  return `${n}人评`
}
</script>

<template>
  <div
    v-if="show && detail"
    class="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/80 backdrop-blur-sm sm:p-4"
    @click.self="$emit('close')"
  >
    <div
      ref="dialogRef"
      role="dialog"
      aria-modal="true"
      :aria-label="`${detail.title} 详情`"
      tabindex="-1"
      class="w-full sm:max-w-3xl h-[92vh] sm:h-auto sm:max-h-[88vh] flex flex-col rounded-t-3xl sm:rounded-2xl bg-surface border-t sm:border border-white/10 shadow-2xl overflow-hidden focus:outline-none"
    >
      <!-- Hero Banner -->
      <div class="relative shrink-0 overflow-hidden bg-slate-950">
        <div
          v-if="detail.backdrop || detail.poster"
          class="absolute inset-0 bg-cover bg-center opacity-25 blur-xl scale-110"
          :style="{ backgroundImage: `url(${detail.backdrop || detail.poster})` }"
        />
        <div class="absolute inset-0 bg-gradient-to-t from-surface via-surface/75 to-black/40" />

        <button
          ref="closeBtnRef"
          type="button"
          aria-label="关闭详情"
          @click="$emit('close')"
          class="absolute top-3 right-3 z-10 p-2 rounded-full bg-black/50 hover:bg-black/70 text-slate-200 backdrop-blur-md focus:outline-none focus:ring-2 focus:ring-cyan-400"
        >
          <X class="w-5 h-5" />
        </button>

        <div class="relative p-4 sm:p-6 flex gap-4 sm:gap-5 items-end">
          <img
            v-if="detail.poster"
            :src="detail.poster"
            :alt="detail.title"
            class="w-24 sm:w-32 aspect-[2/3] rounded-xl object-cover shadow-xl border border-white/10 shrink-0 bg-slate-900"
          />
          <div class="min-w-0 flex-1 space-y-1.5 pb-0.5">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="px-2 py-0.5 rounded-md text-[10px] font-medium bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                {{ detail.media_type === 'movie' ? '电影' : '剧集' }}
              </span>
              <span v-if="detail.year" class="text-xs text-slate-300">{{ detail.year }}</span>
              <span v-if="detail.episodes_info || detail.episodes_count" class="text-xs text-emerald-300">
                {{ detail.episodes_info || `共 ${detail.episodes_count} 集` }}
              </span>
            </div>

            <h2 class="text-lg sm:text-2xl font-bold text-white leading-snug break-words">
              {{ detail.title }}
            </h2>
            <p v-if="detail.original_title && detail.original_title !== detail.title" class="text-xs text-slate-400 truncate">
              {{ detail.original_title }}
            </p>

            <div v-if="detail.genres?.length || detail.countries?.length" class="flex items-center gap-1.5 flex-wrap pt-1">
              <span
                v-for="g in detail.genres"
                :key="g"
                class="px-2 py-0.5 rounded-full bg-white/10 text-[11px] text-slate-200"
              >
                {{ g }}
              </span>
              <span v-if="detail.countries?.length" class="text-[11px] text-slate-400 flex items-center gap-1 ml-1">
                <Globe class="w-3 h-3" />
                {{ detail.countries.join(' / ') }}
              </span>
            </div>
          </div>
        </div>
      </div>

      <!-- Scrollable Body -->
      <div class="flex-1 overflow-y-auto px-4 sm:px-6 py-4 space-y-5">
        <!-- Ratings Row: Domestic (Douban) + Foreign (Rotten Tomatoes / IMDb / TMDB) -->
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          <!-- Douban -->
          <div class="rounded-xl bg-panel/80 border border-emerald-500/20 p-3 flex flex-col justify-between">
            <div class="flex items-center justify-between text-[11px] text-emerald-400 font-medium">
              <span>豆瓣评分</span>
              <Star class="w-3.5 h-3.5 fill-emerald-400" />
            </div>
            <div class="mt-1.5 flex items-baseline gap-1.5">
              <span class="text-xl font-bold text-white">{{ detail.ratings?.douban || '暂无' }}</span>
              <span v-if="detail.ratings?.douban_votes" class="text-[10px] text-slate-400">
                {{ formatVotes(detail.ratings.douban_votes) }}
              </span>
            </div>
          </div>

          <!-- Rotten Tomatoes Critics -->
          <div class="rounded-xl bg-panel/80 border border-rose-500/20 p-3 flex flex-col justify-between">
            <div class="flex items-center justify-between text-[11px] text-rose-400 font-medium">
              <span>烂番茄新鲜度</span>
              <span>🍅</span>
            </div>
            <div class="mt-1.5 flex items-baseline gap-1.5">
              <span class="text-xl font-bold text-white">{{ detail.ratings?.rt_critics || '暂无' }}</span>
              <span v-if="detail.ratings?.rt_audience" class="text-[10px] text-amber-300">
                爆米花 {{ detail.ratings.rt_audience }}
              </span>
            </div>
          </div>

          <!-- IMDb -->
          <div class="rounded-xl bg-panel/80 border border-amber-500/20 p-3 flex flex-col justify-between">
            <div class="flex items-center justify-between text-[11px] text-amber-400 font-medium">
              <span>IMDb 评分</span>
              <span class="text-[10px] font-bold px-1 rounded bg-amber-400/20">IMDb</span>
            </div>
            <div class="mt-1.5 flex items-baseline gap-1.5">
              <span class="text-xl font-bold text-white">{{ detail.ratings?.imdb || '暂无' }}</span>
              <span v-if="detail.imdb_id" class="text-[10px] text-slate-500">{{ detail.imdb_id }}</span>
            </div>
          </div>

          <!-- TMDB / Metacritic -->
          <div class="rounded-xl bg-panel/80 border border-cyan-500/20 p-3 flex flex-col justify-between">
            <div class="flex items-center justify-between text-[11px] text-cyan-400 font-medium">
              <span>{{ detail.ratings?.metacritic ? 'Metacritic' : 'TMDB 评分' }}</span>
              <Loader2 v-if="loading" class="w-3.5 h-3.5 animate-spin text-slate-400" />
            </div>
            <div class="mt-1.5 flex items-baseline gap-1.5">
              <span class="text-xl font-bold text-white">
                {{ detail.ratings?.metacritic || detail.ratings?.tmdb || '暂无' }}
              </span>
              <span v-if="detail.next_air_date" class="text-[10px] text-cyan-300 truncate">
                下集 {{ detail.next_air_date }}
              </span>
            </div>
          </div>
        </div>

        <!-- Overview -->
        <div class="space-y-1.5">
          <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-400">剧情简介</h3>
          <p class="text-sm leading-relaxed text-slate-200 whitespace-pre-line">
            {{ detail.overview || '暂无简介' }}
          </p>
        </div>

        <!-- Cast & Crew -->
        <div v-if="detail.directors?.length || detail.actors?.length" class="space-y-2 text-xs">
          <div v-if="detail.directors?.length" class="flex items-start gap-2">
            <span class="text-slate-400 shrink-0 w-10">导演</span>
            <span class="text-slate-200">{{ detail.directors.join(' / ') }}</span>
          </div>
          <div v-if="detail.actors?.length" class="flex items-start gap-2">
            <span class="text-slate-400 shrink-0 w-10 flex items-center gap-0.5"><Users class="w-3 h-3" />主演</span>
            <span class="text-slate-200 leading-relaxed">{{ detail.actors.join(' / ') }}</span>
          </div>
        </div>

        <!-- Extra metadata links -->
        <div class="flex items-center gap-3 flex-wrap text-xs text-slate-400 pt-1">
          <span v-if="detail.pubdate" class="flex items-center gap-1">
            <Calendar class="w-3.5 h-3.5" /> 上映/首播：{{ detail.pubdate }}
          </span>
          <a
            v-if="detail.douban_id"
            :href="`https://movie.douban.com/subject/${detail.douban_id}/`"
            target="_blank"
            class="inline-flex items-center gap-1 text-emerald-400 hover:underline"
          >
            豆瓣主页 <ExternalLink class="w-3 h-3" />
          </a>
          <a
            v-if="detail.ratings?.rt_url"
            :href="detail.ratings.rt_url"
            target="_blank"
            class="inline-flex items-center gap-1 text-rose-400 hover:underline"
          >
            烂番茄主页 <ExternalLink class="w-3 h-3" />
          </a>
        </div>
      </div>

      <!-- Sticky Action Footer (mobile & desktop friendly) -->
      <div class="shrink-0 p-4 border-t border-white/10 bg-panel/80 flex items-center gap-3">
        <button
          @click="$emit('download', mergedItem()); $emit('close')"
          class="flex-1 flex items-center justify-center gap-2 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-emerald-500 hover:opacity-95 text-slate-950 font-semibold text-sm transition"
        >
          <Download class="w-4 h-4" />
          搜夸克下载
        </button>
        <button
          v-if="subscribed && detail.media_type === 'movie'"
          type="button"
          @click="$emit('manage-sub', mergedItem()); $emit('close')"
          class="flex-1 flex items-center justify-center gap-2 py-3 rounded-xl bg-white/10 hover:bg-white/15 text-white font-semibold text-sm border border-white/10 transition"
        >
          <BellPlus class="w-4 h-4 text-emerald-400" />
          管理已有订阅
        </button>
        <button
          v-else
          type="button"
          @click="$emit('subscribe', mergedItem()); $emit('close')"
          class="flex-1 flex items-center justify-center gap-2 py-3 rounded-xl bg-white/10 hover:bg-white/15 text-white font-semibold text-sm border border-white/10 transition"
        >
          <BellPlus class="w-4 h-4 text-cyan-400" />
          {{ subscribed ? '再次订阅 / 追新季' : '订阅自动追更' }}
        </button>
      </div>
    </div>
  </div>
</template>
