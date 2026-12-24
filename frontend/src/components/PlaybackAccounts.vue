<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { Cloud, Plus, Pencil, RefreshCw, Trash2, CheckCircle2, Upload, KeyRound, Settings } from 'lucide-vue-next'
import { api } from '../api/client'

const emit = defineEmits(['toast', 'settings'])
const stores = ref([])
const info = ref(null)
const busy = ref(false)
const error = ref('')
const testStates = ref({}) // aid -> { ok: bool, label: string }

// Cookie + mobile editor
const formMode = ref(null) // null | { kind: 'add' | 'edit', aid?, name, cookie, mobile, clear_mobile, enabled, isPrimary }

// Optional TV QR auth
const selectedTv = ref(null)
const tvAuth = ref(null)
const showAddTv = ref(false)
const newTvName = ref('')

const stateLabel = {
  ready: '已就绪',
  no_mobile: '仅 Cookie（缺移动参数）',
  disabled: '已停用',
  unbound: '未配置 Cookie',
  scan: '等待扫码',
  expired: '二维码过期',
  pending: '等待手机确认',
  device_limit: '设备数超限',
  token_invalid: '令牌失效',
  unavailable: '组件不可用',
}

const cookieStores = computed(() => stores.value.filter((s) => s.type === 'quark_cookie' || s.type === 'quark_cookie_primary'))
const tvStores = computed(() => stores.value.filter((s) => s.type === 'quark_tv'))

const toast = (text, type = 'success') => emit('toast', { type, text })
let timer

async function refresh() {
  const s = await api.storageList()
  info.value = s
  stores.value = s.items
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

function openAddCookie() {
  formMode.value = {
    kind: 'add',
    aid: '',
    name: '',
    cookie: '',
    mobile: '',
    clear_mobile: false,
    enabled: true,
    isPrimary: false,
  }
}

function openEditCookie(s) {
  formMode.value = {
    kind: 'edit',
    aid: s.aid,
    name: s.name,
    cookie: '',
    mobile: '',
    clear_mobile: false,
    enabled: Boolean(s.enabled),
    isPrimary: s.type === 'quark_cookie_primary',
    has_cookie: Boolean(s.has_cookie),
    has_mobile: Boolean(s.has_mobile),
  }
}

async function importJson(event) {
  const picker = event.target
  const file = picker.files?.[0]
  if (!file) return
  try {
    if (file.size > 1024 * 1024) throw Error()
    const data = JSON.parse(await file.text())
    const account = data.accounts?.length === 1 ? data.accounts[0] : data
    if (account.mobile) {
      const url = new URL(account.mobile)
      if (
        url.origin !== 'https://drive-m.quark.cn' ||
        !url.pathname.startsWith('/1/clouddrive/') ||
        !['kps', 'sign', 'vcode', 'ut'].every((k) => url.searchParams.get(k))
      ) {
        throw Error()
      }
      formMode.value.mobile = account.mobile
      formMode.value.clear_mobile = false
    }
    if (!formMode.value.isPrimary && account.cookie && String(account.cookie).includes('=')) {
      formMode.value.cookie = account.cookie
    }
    if (!formMode.value.isPrimary && !formMode.value.name && account.name) {
      formMode.value.name = String(account.name).slice(0, 40)
    }
    toast('已读取配置文件，保存后生效')
  } catch {
    toast('请选择有效的单账号 Quark302 settings.json', 'error')
  } finally {
    picker.value = ''
  }
}

function normalizeMobileInput(raw) {
  let s = String(raw || '').trim()
  if (!s) return ''
  // Extract drive-m.quark.cn URL if user pasted a full cURL command or copied HTML-escaped query string.
  const m = s.match(/https:\/\/drive-m\.quark\.cn\/1\/clouddrive\/[^\s"'\\]+/i)
  if (m) s = m[0]
  return s.replaceAll('&amp;', '&')
}

const mobileCheck = computed(() => {
  const raw = formMode.value?.mobile || ''
  if (!raw.trim() || formMode.value?.clear_mobile) return null
  const normalized = normalizeMobileInput(raw)
  try {
    const u = new URL(normalized)
    if (u.origin !== 'https://drive-m.quark.cn' || !u.pathname.startsWith('/1/clouddrive/')) {
      return { ok: false, text: '域名应为 https://drive-m.quark.cn/1/clouddrive/...' }
    }
    const missing = ['kps', 'sign', 'vcode', 'ut'].filter((k) => !u.searchParams.get(k))
    if (missing.length) {
      return { ok: false, text: `缺少必要参数：${missing.join('、')}` }
    }
    return { ok: true, text: '参数齐全（kps / sign / vcode / ut）', normalized }
  } catch {
    return { ok: false, text: '未识别到有效的 drive-m.quark.cn 完整 URL' }
  }
})

function saveCookieStore() {
  const f = formMode.value
  const cleanedMobile = f.clear_mobile ? '' : normalizeMobileInput(f.mobile)
  if (cleanedMobile && mobileCheck.value && !mobileCheck.value.ok) {
    toast(mobileCheck.value.text, 'error')
    return
  }
  run(async () => {
    if (f.kind === 'add') {
      await api.cookieStorageAdd({ name: f.name, cookie: f.cookie, mobile: cleanedMobile })
      toast('已添加夸克账号，可到「任务管理」创建同步任务')
    } else if (f.isPrimary) {
      await api.cookieStorageUpdate(f.aid, { name: f.name, mobile: cleanedMobile, clear_mobile: f.clear_mobile })
      delete testStates.value[f.aid]
      toast('主存储账号已更新')
    } else {
      await api.cookieStorageUpdate(f.aid, {
        name: f.name,
        cookie: f.cookie,
        mobile: cleanedMobile,
        clear_mobile: f.clear_mobile,
        enabled: f.enabled,
      })
      delete testStates.value[f.aid]
      toast('账号配置已更新')
    }
    formMode.value = null
    await refresh()
  })
}

function testCookie(s) {
  run(async () => {
    try {
      const r = await api.cookieStorageTest(s.aid)
      testStates.value[s.aid] = { ok: Boolean(r.ok), label: r.ok ? (r.has_mobile ? '有效 · 已配移动参数' : '有效 · 缺移动参数') : '失效' }
      toast(r.message, r.ok ? 'success' : 'error')
    } catch (e) {
      const is401 = /401|失效|踢下线/.test(e.message || '')
      testStates.value[s.aid] = { ok: false, label: is401 ? 'Cookie 已失效 (401)' : '检测失败' }
      throw e
    }
  })
}

function delCookie(s) {
  if (!window.confirm(`确认删除播放账号「${s.name}」？不会删除网盘文件或已有 STRM。`)) return
  run(async () => {
    await api.cookieStorageDelete(s.aid)
    await refresh()
    toast('账号已删除')
  })
}

// Optional TV QR methods
async function addTv() {
  await run(async () => {
    const r = await api.storageAdd(newTvName.value)
    showAddTv.value = false
    newTvName.value = ''
    await refresh()
    selectedTv.value = r.aid
    tvAuth.value = await api.storageStatus(r.aid)
  })
}

function chooseTv(aid) {
  run(async () => {
    selectedTv.value = aid
    tvAuth.value = await api.storageStatus(aid)
  })
}

function tvAuthAction(op) {
  run(async () => {
    if (op === 'reset' && !window.confirm('确认重新授权此失败的 TV 账号？')) return
    tvAuth.value = await api.storageAuth(selectedTv.value, op)
    await refresh()
  })
}

function renameTv(s) {
  const name = window.prompt('TV 账号名称', s.name)
  if (name && name !== s.name) {
    run(async () => {
      await api.storageRename(s.aid, name)
      await refresh()
    })
  }
}

const tvLabel = (aid) => tvStores.value.find((s) => s.aid === aid)?.name || aid

onMounted(() => {
  run(refresh)
  timer = setInterval(() => {
    if (!busy.value && !document.hidden) {
      api.storageList().then((s) => {
        info.value = s
        stores.value = s.items
      }).catch(() => {})
    }
  }, 10000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <section class="rounded-2xl bg-surface border border-white/10 p-5 sm:p-6 space-y-5">
    <div class="flex items-center justify-between gap-3 flex-wrap">
      <div>
        <h2 class="text-base font-semibold text-white">存储管理（夸克 Cookie + 移动端参数）</h2>
        <p class="text-xs text-slate-400 mt-0.5">
          使用 Cookie + 移动端参数直连，不受 TV 设备数量限制，支持原画回落。配置完成后到左侧「任务管理」添加同步任务。
        </p>
      </div>
      <div class="flex gap-2">
        <button type="button" class="action" @click="run(refresh)" :disabled="busy">
          <RefreshCw class="w-3.5 h-3.5" />刷新
        </button>
        <button type="button" class="action primary" @click="openAddCookie" :disabled="busy">
          <Plus class="w-3.5 h-3.5" />添加夸克账号
        </button>
      </div>
    </div>

    <p v-if="info && !info.enabled" class="rounded-xl bg-amber-500/10 border border-amber-400/25 px-4 py-2.5 text-xs text-amber-200">
      内置 302 播放网关尚未开启，请到左侧「302 播放策略」勾选「启用内置 302 播放网关」并保存。
    </p>
    <p v-if="error" class="rounded-xl bg-rose-500/10 border border-rose-500/30 px-3.5 py-2 text-xs text-rose-300">{{ error }}</p>

    <!-- Add / Edit Cookie + Mobile Form -->
    <form v-if="formMode" @submit.prevent="saveCookieStore" class="rounded-xl border border-cyan-500/35 bg-canvas/80 p-4 space-y-3.5">
      <div class="flex items-center justify-between gap-2 flex-wrap">
        <h3 class="text-sm font-semibold text-white">
          {{ formMode.kind === 'add' ? '添加夸克 Cookie 账号' : formMode.isPrimary ? '编辑主存储账号（改名 / 移动参数）' : '编辑夸克 Cookie 账号' }}
        </h3>
        <label class="action cursor-pointer">
          <Upload class="w-3.5 h-3.5" />从 Quark302 JSON 导入
          <input type="file" class="hidden" accept=".json" @change="importJson" />
        </label>
      </div>

      <div class="grid sm:grid-cols-2 gap-3">
        <label class="field">
          <span>账号名称（可自定义，如：夸克主 / 夸克二）</span>
          <input v-model.trim="formMode.name" required maxlength="40" placeholder="例如：夸克二" />
        </label>
        <label v-if="!formMode.isPrimary && formMode.kind === 'edit'" class="flex items-center gap-2 text-xs text-slate-300 self-end pb-2 cursor-pointer">
          <input type="checkbox" v-model="formMode.enabled" class="accent-cyan-400" />启用该播放账号
        </label>
      </div>

      <label v-if="!formMode.isPrimary" class="field">
        <span>夸克 Cookie</span>
        <textarea
          v-model="formMode.cookie"
          rows="2"
          :required="formMode.kind === 'add'"
          :placeholder="formMode.kind === 'edit' ? '已保存，留空不修改' : '粘贴完整的 pan.quark.cn Cookie...'"
          class="font-mono"
        />
      </label>
      <p v-else class="text-xs text-slate-400 flex items-center gap-1.5">
        主存储账号的 Cookie 在「设置 → 1. 存储账号」中统一维护。
        <button type="button" class="text-cyan-300 underline inline-flex items-center gap-1" @click="emit('settings')">
          <Settings class="w-3 h-3" />前往设置
        </button>
      </p>

      <label class="field">
        <span>夸克移动端请求 URL（`drive-m.quark.cn` 完整链接，可选；不填则走 Cookie 原画中转）</span>
        <input
          v-model.trim="formMode.mobile"
          type="password"
          autocomplete="new-password"
          :disabled="formMode.clear_mobile"
          :placeholder="formMode.has_mobile ? '已保存，留空不修改' : '支持直接粘贴完整 URL 或 cURL 命令，自动提取参数'"
        />
        <span
          v-if="mobileCheck"
          class="text-[11px]"
          :class="mobileCheck.ok ? 'text-emerald-300' : 'text-amber-300'"
        >
          {{ mobileCheck.text }}
        </span>
      </label>

      <details class="rounded-lg bg-surface/60 border border-white/10 px-3 py-2 text-[11px] text-slate-300">
        <summary class="cursor-pointer text-cyan-300">如何获取移动端参数？（免 Root 安卓真机）</summary>
        <ul class="mt-2 space-y-1 text-slate-400 list-disc pl-4 leading-relaxed">
          <li><b class="text-slate-200">零抓包先用</b>：不填也能在「智能回落」下直接播放原画（适合局域网）。</li>
          <li><b class="text-slate-200">有 iPhone / iPad</b>：装 ProxyPin / Stream，开系统证书信任后搜 <code>drive-m.quark.cn</code>，夸克 App 播个视频复制完整 URL。</li>
          <li><b class="text-slate-200">只有安卓</b>：不折腾主力机，用电脑 <b>MuMu / 雷电模拟器</b> 勾选开启 Root，装 ProxyPin / Reqable 一键安装系统证书即可抓到。</li>
          <li><b class="text-slate-200">已有 Quark302</b>：直接点右上角「从 Quark302 JSON 导入」。详细说明见 <code>docs/quark-mobile-capture.md</code>。</li>
        </ul>
      </details>

      <label v-if="formMode.kind === 'edit' && formMode.has_mobile" class="flex items-center gap-2 text-xs text-slate-400 cursor-pointer">
        <input type="checkbox" v-model="formMode.clear_mobile" class="accent-cyan-400" />清除已保存的移动端参数
      </label>

      <div class="flex justify-end gap-2">
        <button type="button" class="action" @click="formMode = null">取消</button>
        <button class="action primary" :disabled="busy">保存账号</button>
      </div>
    </form>

    <!-- Cookie Account Cards -->
    <div class="space-y-2.5">
      <div
        v-for="s in cookieStores"
        :key="s.aid"
        class="rounded-xl border border-white/10 bg-canvas/60 p-4 flex flex-wrap items-center justify-between gap-3"
      >
        <div class="flex items-center gap-3 min-w-0">
          <div class="w-9 h-9 rounded-xl bg-cyan-500/15 border border-cyan-400/25 flex items-center justify-center text-cyan-300 shrink-0">
            <Cloud class="w-5 h-5" />
          </div>
          <div class="min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="text-sm font-semibold text-white truncate">{{ s.name }}</span>
              <span
                class="text-[11px] px-2 py-0.5 rounded-full"
                :class="
                  testStates[s.aid]
                    ? testStates[s.aid].ok
                      ? 'bg-emerald-500/15 text-emerald-300'
                      : 'bg-rose-500/15 text-rose-300'
                    : s.state === 'ready'
                      ? 'bg-cyan-500/15 text-cyan-200'
                      : s.state === 'no_mobile'
                        ? 'bg-amber-500/15 text-amber-300'
                        : 'bg-white/10 text-slate-300'
                "
              >
                {{ testStates[s.aid] ? testStates[s.aid].label : s.state === 'ready' ? '已配置' : stateLabel[s.state] || s.state }}
              </span>
            </div>
            <p class="text-[11px] text-slate-400 mt-0.5">
              {{ s.type === 'quark_cookie_primary' ? '主账号（联动自动追剧转存）' : '独立播放账号（只读同步）' }}
              · Cookie {{ s.has_cookie ? '已配置' : '未配置' }}
              · 移动参数 {{ s.has_mobile ? '已配置' : '未配置' }}
            </p>
          </div>
        </div>
        <div class="flex flex-wrap gap-2">
          <button type="button" class="action" :disabled="busy || !s.has_cookie" @click="testCookie(s)">
            <CheckCircle2 class="w-3.5 h-3.5" />检测
          </button>
          <button type="button" class="action" :disabled="busy" @click="openEditCookie(s)">
            <Pencil class="w-3.5 h-3.5" />编辑 / 改名
          </button>
          <button v-if="s.type === 'quark_cookie_primary'" type="button" class="action" :disabled="busy" @click="emit('settings')">
            <Settings class="w-3.5 h-3.5" />改 Cookie
          </button>
          <button v-if="s.type === 'quark_cookie'" type="button" class="action text-rose-300" :disabled="busy" @click="delCookie(s)">
            <Trash2 class="w-3.5 h-3.5" />删除
          </button>
        </div>
      </div>
    </div>

    <!-- Optional Collapsed TV QR Accounts -->
    <details v-if="info?.available" class="pt-3 border-t border-white/10">
      <summary class="text-xs text-slate-400 cursor-pointer hover:text-cyan-300 flex items-center gap-1.5">
        <KeyRound class="w-3.5 h-3.5" />可选：夸克 TV 扫码账号（受官方设备数量限制，不推荐主力使用）
      </summary>
      <div class="space-y-3 mt-3">
        <div class="flex justify-end gap-2">
          <button type="button" class="action" @click="showAddTv = !showAddTv" :disabled="busy">
            <Plus class="w-3.5 h-3.5" />添加 TV 账号
          </button>
        </div>
        <form v-if="showAddTv" class="flex gap-2" @submit.prevent="addTv">
          <input v-model.trim="newTvName" placeholder="TV 账号名称" maxlength="40" required />
          <button class="action primary" :disabled="busy">添加</button>
        </form>
        <div
          v-for="s in tvStores"
          :key="s.aid"
          class="rounded-xl border border-white/10 bg-canvas/50 p-3 flex flex-wrap items-center justify-between gap-2"
        >
          <div>
            <span class="text-xs font-medium text-slate-200">{{ s.name }}</span>
            <span class="ml-2 text-[11px] text-amber-300">{{ stateLabel[s.state] || s.state }}</span>
          </div>
          <div class="flex gap-2">
            <button type="button" class="action" @click="renameTv(s)">改名</button>
            <button type="button" class="action" @click="chooseTv(s.aid)">授权管理</button>
          </div>
        </div>
        <div v-if="selectedTv && tvAuth" class="rounded-xl bg-canvas border border-white/10 p-4 space-y-3">
          <div class="flex justify-between text-xs">
            <b class="text-white">{{ tvLabel(selectedTv) }} · {{ stateLabel[tvAuth.state] || tvAuth.state }}</b>
            <button type="button" class="action" @click="selectedTv = null">关闭</button>
          </div>
          <div class="flex flex-wrap gap-2">
            <button type="button" class="action primary" :disabled="busy || ['ready', 'device_limit', 'token_invalid'].includes(tvAuth.state)" @click="tvAuthAction('start')">生成二维码</button>
            <button type="button" class="action" :disabled="busy || !['scan', 'pending', 'expired'].includes(tvAuth.state)" @click="tvAuthAction('confirm')">已扫码，确认授权</button>
            <button v-if="['device_limit', 'token_invalid'].includes(tvAuth.state)" type="button" class="action" :disabled="busy" @click="tvAuthAction('reset')">重新授权</button>
          </div>
          <img v-if="tvAuth.qr" :src="tvAuth.qr" alt="夸克扫码授权" class="w-44 bg-white p-2 rounded-lg" />
        </div>
      </div>
    </details>
  </section>
</template>

<style scoped>
.action {
  @apply inline-flex items-center gap-1.5 border border-white/15 bg-white/5 hover:bg-white/10 disabled:opacity-40 rounded-lg px-3 py-1.5 text-xs text-slate-200 whitespace-nowrap transition;
}
.action.primary {
  @apply bg-cyan-500/20 border-cyan-400/50 text-cyan-200 hover:bg-cyan-500/30;
}
.field {
  @apply grid gap-1 text-xs text-slate-300;
}
input:not([type='checkbox']),
textarea {
  @apply w-full border border-white/15 rounded-lg px-3 py-2 bg-surface text-xs text-white outline-none focus:border-cyan-400/60;
}
</style>
