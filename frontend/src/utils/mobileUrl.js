// Keep the original query bytes. URLSearchParams treats a literal plus as a space.
const required = ['kps', 'sign', 'vcode', 'ut']

export function mobileUrl(input) {
  const raw = String(input ?? '').trim()
  if (!raw) return ''
  const urls = raw.match(/https:\/\/drive-m\.quark\.cn\/1\/clouddrive\/[^\s"'\\]+/gi) || []
  if (urls.length !== 1) throw Error('请只粘贴一个完整的夸克移动端 URL 或 cURL 请求')
  const value = urls[0].replaceAll('&amp;', '&')
  if (!/^curl(?:\.exe)?\s/i.test(raw) && raw.replaceAll('&amp;', '&') !== value)
    throw Error('链接包含空格或额外内容，请复制完整 URL')
  if (value.includes('#') || /%(?![\da-f]{2})/i.test(value) || value.length > 32768)
    throw Error('链接编码不完整或过长，请重新复制')
  const query = value.slice(value.indexOf('?') + 1)
  const seen = new Set()
  for (const pair of query.split('&')) {
    const i = pair.indexOf('=')
    const name = decodeURIComponent(i < 0 ? pair : pair.slice(0, i))
    if (!required.includes(name)) continue
    if (seen.has(name)) throw Error('登录参数重复，请使用单条请求')
    if (i < 0 || !pair.slice(i + 1)) throw Error('登录参数为空')
    seen.add(name)
  }
  const missing = required.filter(k => !seen.has(k))
  if (missing.length) throw Error('缺少必要参数 ' + missing.join('、'))
  return value
}

export function singleAccount(data) {
  if (Array.isArray(data?.accounts) && data.accounts.length !== 1)
    throw Error('请选择单账号配置')
  const account = data?.accounts?.[0] ?? data
  return { ...account, mobile: mobileUrl(account?.mobile) }
}
