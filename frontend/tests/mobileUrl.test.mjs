import test from 'node:test'
import assert from 'node:assert/strict'
import { mobileUrl, singleAccount } from '../src/utils/mobileUrl.js'

const url = 'https://drive-m.quark.cn/1/clouddrive/batch/file/play/info?kps=ab+c%2Bd%2F%3D&ut=u&sign=s+t&vcode=1'
test('paste, cURL and single-account import preserve signed query bytes', () => {
  assert.equal(mobileUrl(url), url)
  assert.equal(mobileUrl("curl '" + url + "' -H 'Cookie: dummy'"), url)
  assert.equal(mobileUrl(url.replaceAll('&', '&amp;')), url)
  assert.equal(singleAccount({ accounts: [{ mobile: url }] }).mobile, url)
  assert.equal(mobileUrl(''), '')
})
test('reject ambiguous or damaged inputs', () => {
  for (const bad of [url + '&kps=x', url + '%2', url.replace('ab+c', 'ab c'), url + ' ' + url,
    url.replace('drive-m.quark.cn', 'example.com'), url.replace('vcode=1','vcode=')])
    assert.throws(() => mobileUrl(bad))
  assert.throws(() => singleAccount({ accounts: [{mobile:url}, {mobile:url}] }))
})
