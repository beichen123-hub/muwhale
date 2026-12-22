export function isMediaSubscribed(item, subscriptions = []) {
  if (!item || !subscriptions?.length) return false
  const itemType = item.media_type || 'tv'
  const itemTitle = (item.title || '').trim().toLowerCase()
  const itemYear = String(item.year || '').trim()
  const itemTmdb = item.tmdb_id != null && item.tmdb_id !== '' ? Number(item.tmdb_id) : null
  const itemDouban = String(item.douban_id || '').trim()

  return subscriptions.some((s) => {
    if ((s.media_type || 'tv') !== itemType) return false

    const subTmdb = s.tmdb_id != null && s.tmdb_id !== '' ? Number(s.tmdb_id) : null
    const subDouban = String(s.douban_id || '').trim()

    // If both sides have a same-source ID, rely strictly on that ID (never merge distinct IDs by title)
    if (itemTmdb !== null && subTmdb !== null) {
      return itemTmdb === subTmdb
    }
    if (itemDouban && subDouban) {
      return itemDouban === subDouban
    }

    // Fallback: title + year (when both years are known, they must match)
    const subTitle = (s.title || '').trim().toLowerCase()
    if (!itemTitle || itemTitle !== subTitle) return false
    const subYear = String(s.year || '').trim()
    if (itemYear && subYear && itemYear !== subYear) return false
    return true
  })
}
