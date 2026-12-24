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

  playbackStatus: () => request('/api/quark302/status'),
  storageList: () => request('/api/quark302/storages'),
  cookieStorageAdd: (data) => request('/api/quark302/cookie-storages', {method:'POST', body:JSON.stringify(data)}),
  cookieStorageUpdate: (aid, data) => request('/api/quark302/cookie-storages/' + encodeURIComponent(aid), {method:'PUT', body:JSON.stringify(data)}),
  cookieStorageDelete: (aid) => request('/api/quark302/cookie-storages/' + encodeURIComponent(aid), {method:'DELETE'}),
  cookieStorageTest: (aid) => request('/api/quark302/cookie-storages/' + encodeURIComponent(aid) + '/test', {method:'POST', body:'{}'}),
  storageAdd: name => request('/api/quark302/storages',{method:'POST',body:JSON.stringify({name})}),
  storageRename: (aid,name) => request('/api/quark302/storages/'+encodeURIComponent(aid),{method:'PUT',body:JSON.stringify({name})}),
  storageStatus: aid => request('/api/quark302/storages/'+encodeURIComponent(aid)+'/status'),
  storageAuth: (aid,op) => request('/api/quark302/storages/'+encodeURIComponent(aid)+'/auth/'+op,{method:'POST',body:'{}'}),
  storageFolders: (aid,path,page=1) => request('/api/quark302/storages/'+encodeURIComponent(aid)+'/folders?path='+encodeURIComponent(path)+'&page='+page),
  taskList: () => request('/api/quark302/tasks'),
  taskSave: (data,id='') => request('/api/quark302/tasks'+(id?'/'+encodeURIComponent(id):''),{method:id?'PUT':'POST',body:JSON.stringify(data)}),
  taskRun: id => request('/api/quark302/tasks/'+encodeURIComponent(id)+'/run',{method:'POST',body:'{}'}),
  taskRunAll: () => request('/api/quark302/tasks/run-all',{method:'POST',body:'{}'}),
  taskDelete: id => request('/api/quark302/tasks/'+encodeURIComponent(id),{method:'DELETE'}),
  tvStatus: () => request('/api/quark302/tv/status'),
  tvFolders: (path, page=1) => request('/api/quark302/tv/folders?path='+encodeURIComponent(path)+'&page='+page),
  tvAction: op => request('/api/quark302/tv/' + op, {method:'POST', body:'{}'}),
  playbackFiles: (q, page) => request('/api/quark302/files?' + new URLSearchParams({q, page})),
  savePlayback: cfg => request('/api/quark302/config', {method: 'PUT', body: JSON.stringify(cfg)}),
  savePlaybackConfig: cfg => request('/api/quark302/playback-config', {method: 'PUT', body: JSON.stringify(cfg)}),
  saveIntegrationConfig: cfg => request('/api/quark302/integration-config', {method: 'PUT', body: JSON.stringify(cfg)}),
  playbackAction: (op, data = {}) => request('/api/quark302/' + op, {method: 'POST', body: JSON.stringify(data)}),
  async playlist(id, aid = 'cineflow') {
    const res = await fetch('/api/quark302/playlist/' + encodeURIComponent(id) + '?' + new URLSearchParams({aid}), {
      headers: {Authorization: 'Bearer ' + getToken()}, cache: 'no-store',
    })
    if (!res.ok) throw new Error((await res.json()).detail || '播放列表下载失败')
    return res.blob()
  },
  // Settings
  getSettings: () => request('/api/settings'),
  saveSettings: (payload) => request('/api/settings', { method: 'PUT', body: JSON.stringify(payload) }),
  testPansou: (cfg) => request('/api/settings/test/pansou', { method: 'POST', body: JSON.stringify(cfg) }),
  testQuark: (cfg) => request('/api/settings/test/quark', { method: 'POST', body: JSON.stringify(cfg) }),
  testSmartStrm: (payload) => request('/api/settings/test/smartstrm', { method: 'POST', body: JSON.stringify(payload) }),
  testNotify: (payload) => request('/api/settings/test/notify', { method: 'POST', body: JSON.stringify(payload) }),
}
