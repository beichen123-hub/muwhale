<script setup>
import { ref } from 'vue'
import { Sparkles, Lock, User, Loader2, ArrowRight } from 'lucide-vue-next'
import { api, setToken } from '../api/client'

const emit = defineEmits(['logged-in'])

const username = ref('')
const password = ref('')
const loading = ref(false)
const errorMsg = ref('')

async function handleLogin() {
  if (!username.value.trim() || !password.value) {
    errorMsg.value = '请输入用户名和密码'
    return
  }
  loading.value = true
  errorMsg.value = ''
  try {
    const res = await api.login(username.value.trim(), password.value)
    setToken(res.token)
    emit('logged-in', {
      username: res.username,
      isDefaultPassword: res.is_default_password,
    })
  } catch (e) {
    errorMsg.value = e.message || '登录失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="relative min-h-screen flex items-center justify-center px-4 py-10 overflow-hidden">
    <!-- Decorative ambient orbs -->
    <div class="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 w-[520px] h-[320px] rounded-full bg-indigo-600/20 blur-[120px]" />
    <div class="pointer-events-none absolute bottom-0 right-1/4 w-[360px] h-[260px] rounded-full bg-cyan-500/15 blur-[110px]" />

    <div
      class="relative w-full max-w-sm rounded-3xl bg-surface/75 backdrop-blur-2xl border border-white/10 p-7 sm:p-8 shadow-2xl shadow-black/60 space-y-7"
    >
      <div class="text-center space-y-2.5">
        <div
          class="w-14 h-14 mx-auto rounded-2xl bg-gradient-to-br from-indigo-500 via-violet-500 to-cyan-400 flex items-center justify-center text-white shadow-xl shadow-indigo-500/30 ring-1 ring-white/20"
        >
          <Sparkles class="w-7 h-7" />
        </div>
        <div>
          <h1 class="text-2xl font-bold tracking-tight bg-gradient-to-r from-white via-indigo-100 to-cyan-200 bg-clip-text text-transparent">
            云幕 · CineFlow
          </h1>
          <p class="text-xs text-slate-400 mt-1">私人云端影院 · 发现与自动追剧</p>
        </div>
      </div>

      <form @submit.prevent="handleLogin" class="space-y-4">
        <div>
          <label class="block text-xs font-medium text-slate-400 mb-1.5">账号</label>
          <div class="flex items-center gap-2.5 rounded-2xl bg-canvas/80 border border-white/10 focus-within:border-indigo-400 focus-within:ring-2 focus-within:ring-indigo-500/20 px-3.5 py-3 transition">
            <User class="w-4 h-4 text-slate-500 shrink-0" />
            <input
              v-model="username"
              type="text"
              autocomplete="username"
              placeholder="请输入用户名"
              class="w-full bg-transparent text-sm text-white placeholder-slate-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label class="block text-xs font-medium text-slate-400 mb-1.5">密码</label>
          <div class="flex items-center gap-2.5 rounded-2xl bg-canvas/80 border border-white/10 focus-within:border-indigo-400 focus-within:ring-2 focus-within:ring-indigo-500/20 px-3.5 py-3 transition">
            <Lock class="w-4 h-4 text-slate-500 shrink-0" />
            <input
              v-model="password"
              type="password"
              autocomplete="current-password"
              placeholder="请输入密码"
              class="w-full bg-transparent text-sm text-white placeholder-slate-500 focus:outline-none"
            />
          </div>
        </div>

        <div
          v-if="errorMsg"
          class="rounded-xl bg-rose-500/10 border border-rose-500/30 px-3.5 py-2.5 text-xs text-rose-300"
        >
          {{ errorMsg }}
        </div>

        <button
          type="submit"
          :disabled="loading"
          class="w-full flex items-center justify-center gap-2 py-3 rounded-2xl bg-gradient-to-r from-indigo-500 via-violet-500 to-cyan-500 hover:brightness-110 text-white font-semibold text-sm shadow-lg shadow-indigo-500/25 transition disabled:opacity-50"
        >
          <Loader2 v-if="loading" class="w-4 h-4 animate-spin" />
          <span>{{ loading ? '登录中...' : '进入云幕' }}</span>
          <ArrowRight v-if="!loading" class="w-4 h-4" />
        </button>
      </form>
    </div>
  </div>
</template>
