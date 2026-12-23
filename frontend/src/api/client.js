const TOKEN_KEY = 'qp_token'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

async function request(url, options = {}) {
  const token = getToken()
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  }
  const res = await fetch(url, { ...options, headers })
  const text = await res.text()
  let data = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = { detail: text }
  }
  if (res.status === 401 && !url.includes('/api/auth/login')) {
    setToken('')
    window.dispatchEvent(new Event('qp-unauthorized'))
  }
  if (!res.ok) {
    throw new Error(data?.detail || data?.message || `请求失败 (${res.status})`)
  }
  return data
}

export const api = {
  // Auth
  authStatus: () => request('/api/auth/status'),
  login: (username, password) =>
    request('/api/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),
  changePassword: (payload) =>
    request('/api/auth/change-password', { method: 'POST', body: JSON.stringify(payload) }),

  // Discover
  getBoard: (board, page = 1, options = {}, year = null) => {
    const p = new URLSearchParams({ board, page: String(page) })
    if (year) p.set('year', String(year))
    return request(`/api/discover/boards?${p.toString()}`, options)
  },
  searchPosters: (q, options = {}) =>
    request(`/api/discover/search?q=${encodeURIComponent(q)}`, options),
  getMediaDetail: (item, options = {}) => {
    const p = new URLSearchParams({
      title: item.title || '',
      media_type: item.media_type || 'tv',
      douban_id: item.douban_id || '',
    })
    if (item.tmdb_id) p.set('tmdb_id', String(item.tmdb_id))
    return request(`/api/discover/detail?${p.toString()}`, options)
  },
  enrichMedia: (title, mediaType = 'tv', tmdbId = null, options = {}) => {
    const p = new URLSearchParams({ title, media_type: mediaType })
    if (tmdbId) p.set('tmdb_id', String(tmdbId))
    return request(`/api/discover/enrich?${p.toString()}`, options)
  },

  // PanSou & Transfer
  searchQuark: (kw, refresh = false, options = {}) =>
    request(`/api/pansou/search?kw=${encodeURIComponent(kw)}&refresh=${refresh}`, options),
  previewShare: (payload, options = {}) =>
    request('/api/pansou/preview', { method: 'POST', body: JSON.stringify(payload), ...options }),
  saveManual: (payload) =>
    request('/api/pansou/save', { method: 'POST', body: JSON.stringify(payload) }),
  autoBestSave: (payload) =>
    request('/api/pansou/auto-best', { method: 'POST', body: JSON.stringify(payload) }),

  // Quark
  checkQuarkAccount: () => request('/api/quark/account'),
  listQuarkDirs: (pdirFid = '0') => request(`/api/quark/dirs?pdir_fid=${encodeURIComponent(pdirFid)}`),
  suggestDir: (title, category = 'tv', year = '', season = 1, options = {}) => {
    const p = new URLSearchParams({ title, category, year: year || '', season: String(season) })
    return request(`/api/quark/suggest-dir?${p.toString()}`, options)
  },

  // Subscriptions
  listSubscriptions: (options = {}) => request('/api/subscriptions', options),
  getSubscriptionConflicts: (options = {}) => request('/api/subscriptions/conflicts', options),
  createSubscription: (payload) =>
    request('/api/subscriptions', { method: 'POST', body: JSON.stringify(payload) }),
  updateSubscription: (id, payload) =>
    request(`/api/subscriptions/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteSubscription: (id) => request(`/api/subscriptions/${id}`, { method: 'DELETE' }),
  runSubscription: (id) => request(`/api/subscriptions/${id}/run`, { method: 'POST' }),
  listLogs: (limit = 100) => request(`/api/subscriptions/logs/all?limit=${limit}`),

  // Settings
  getSettings: () => request('/api/settings'),
  saveSettings: (payload) => request('/api/settings', { method: 'PUT', body: JSON.stringify(payload) }),
  testPansou: (cfg) => request('/api/settings/test/pansou', { method: 'POST', body: JSON.stringify(cfg) }),
  testQuark: (cfg) => request('/api/settings/test/quark', { method: 'POST', body: JSON.stringify(cfg) }),
  testSmartStrm: (payload) => request('/api/settings/test/smartstrm', { method: 'POST', body: JSON.stringify(payload) }),
  testNotify: (payload) => request('/api/settings/test/notify', { method: 'POST', body: JSON.stringify(payload) }),
}
