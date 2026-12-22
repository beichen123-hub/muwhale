<script setup>
import { Download, BellPlus, Star } from 'lucide-vue-next'

defineProps({
  item: { type: Object, required: true },
  subscribed: { type: Boolean, default: false },
})

defineEmits(['select', 'download', 'subscribe'])
</script>

<template>
  <div
    class="group relative flex flex-col overflow-hidden rounded-2xl bg-surface/80 border border-white/[0.06] hover:border-indigo-400/50 transition-all duration-300 hover:-translate-y-1.5 shadow-lg shadow-black/40 hover:shadow-indigo-500/20"
  >
    <div class="relative aspect-[2/3] w-full overflow-hidden bg-slate-900">
      <button
        type="button"
        :aria-label="`查看《${item.title}》详情`"
        @click="$emit('select', item)"
        class="block h-full w-full text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-400 cursor-pointer"
      >
        <img
          v-if="item.poster"
          :src="item.poster"
          :alt="item.title"
          loading="lazy"
          class="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
        />
        <div
          v-else
          class="flex h-full w-full items-center justify-center text-slate-600 text-xs px-3 text-center"
        >
          {{ item.title }}
        </div>
      </button>

      <!-- Subtle bottom vignette -->
      <div class="pointer-events-none absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-black/85 via-black/30 to-transparent" />

      <!-- Rating pill -->
      <div
        v-if="item.rating"
        class="pointer-events-none absolute top-2 left-2 flex items-center gap-1 rounded-full bg-black/65 backdrop-blur-md border border-white/10 px-2 py-0.5 text-[11px] font-semibold text-amber-300 shadow"
      >
        <Star class="w-3 h-3 fill-amber-400 text-amber-400" />
        <span>{{ item.rating }}</span>
      </div>

      <!-- Subscribed pill -->
      <div
        v-if="subscribed"
        class="pointer-events-none absolute top-2 right-2 flex items-center gap-1 rounded-full bg-emerald-500/90 backdrop-blur-md px-2 py-0.5 text-[10px] font-semibold text-slate-950 shadow"
      >
        <span class="w-1.5 h-1.5 rounded-full bg-slate-950 animate-pulse" />
        追剧中
      </div>

      <!-- Episode / status badge -->
      <div
        v-if="item.episodes_info"
        class="absolute bottom-2 left-2 right-2 sm:group-hover:opacity-0 transition-opacity pointer-events-none"
      >
        <span class="inline-block max-w-full truncate rounded-md bg-black/60 backdrop-blur-md border border-white/10 px-1.5 py-0.5 text-[10px] text-slate-200">
          {{ item.episodes_info }}
        </span>
      </div>

      <!-- Desktop hover glass action bar -->
      <div
        class="hidden sm:flex absolute inset-x-2 bottom-2 opacity-0 translate-y-2 group-hover:opacity-100 group-hover:translate-y-0 group-focus-within:opacity-100 group-focus-within:translate-y-0 transition-all duration-200 gap-1.5"
      >
        <button
          type="button"
          @click.stop="$emit('download', item)"
          class="flex-1 flex items-center justify-center gap-1 rounded-xl bg-gradient-to-r from-indigo-500 to-cyan-500 hover:brightness-110 text-white font-semibold text-xs py-2 shadow-lg transition focus:outline-none focus:ring-2 focus:ring-cyan-300"
        >
          <Download class="w-3.5 h-3.5" />
          下载
        </button>
        <button
          type="button"
          @click.stop="$emit('subscribe', item)"
          class="flex-1 flex items-center justify-center gap-1 rounded-xl bg-black/70 hover:bg-black/85 border border-white/15 text-white font-medium text-xs py-2 backdrop-blur-md transition focus:outline-none focus:ring-2 focus:ring-cyan-300"
        >
          <BellPlus class="w-3.5 h-3.5 text-cyan-300" />
          {{ subscribed ? (item.media_type === 'movie' ? '管理订阅' : '追新季') : '订阅' }}
        </button>
      </div>
    </div>

    <div class="px-2.5 py-2.5 flex-1 flex flex-col justify-between bg-gradient-to-b from-surface/90 to-surface">
      <button
        type="button"
        @click="$emit('select', item)"
        class="text-left text-xs sm:text-[13px] font-semibold text-slate-100 line-clamp-1 hover:text-indigo-200 focus:outline-none focus-visible:text-cyan-300 focus-visible:underline transition-colors"
        :title="item.title"
      >
        {{ item.title }}
      </button>
      <div class="mt-1 flex items-center justify-between text-[10px] sm:text-[11px] text-slate-400">
        <span class="truncate">{{ item.year || (item.media_type === 'movie' ? '电影' : '剧集') }}</span>
        <span
          class="px-1.5 py-0.2 rounded text-[9px] font-medium uppercase"
          :class="item.source === 'tmdb' ? 'bg-cyan-500/10 text-cyan-300' : 'bg-emerald-500/10 text-emerald-300'"
        >
          {{ item.source === 'tmdb' ? 'TMDB' : '豆瓣' }}
        </span>
      </div>
    </div>
  </div>
</template>
