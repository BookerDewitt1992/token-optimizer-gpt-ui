// The isolated launcher publishes one numeric record per approved thread in the temporary
// preview. Never request a URL from a file, DOM event or host message.
export function parseFeedMeta(raw) {
  if (typeof raw !== 'string' || !/^(?:[0-9a-f]{64}\.){1,4}[0-9a-f]{64}$/.test(raw)) return null
  const ids = raw.split('.')
  const key = ids.pop()
  return new Set(ids).size === ids.length ? {ids, key} : null
}
const decodeHex = s => Uint8Array.from(s.match(/../g), part => parseInt(part, 16))

export async function connectScore(feed, id) {
  const utf8 = new TextEncoder()
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', utf8.encode(id)))
  const slot = feed.ids.findIndex(hash => decodeHex(hash).every((byte,i) => digest[i] === byte))
  if (slot < 0) return null
  const key = await crypto.subtle.importKey('raw', decodeHex(feed.key),
    {name:'HMAC', hash:'SHA-256'}, false, ['verify'])
  return async signal => {
    const reply = await fetch('/token-optimizer-quality.json',
      {signal, mode:'same-origin', cache:'no-store', credentials:'omit', redirect:'error', referrerPolicy:'no-referrer'})
    if (!reply.ok) throw Error()
    const content = await reply.text()
    if (content.length !== 512 * feed.ids.length) throw Error()
    const match = /^\["([a-f0-9]{64})",(.+)\] *$/.exec(content.slice(slot * 512, (slot + 1) * 512))
    if (!match || !await crypto.subtle.verify('HMAC', key, decodeHex(match[1]), utf8.encode(match[2]))) throw Error()
    const data = JSON.parse(match[2])
    if (data === null) return null
    if (!Array.isArray(data) || data.length !== 14 || data[0] !== feed.ids[slot]) throw Error()
    const [, contextTokens, contextWindow, totalTokens, observedAtMs, score, grade, curve, checkedAtMs,
      startedAtMs, toolCalls, compactions, checkpoints, checkpointAtMs] = data
    if (!Number.isSafeInteger(checkedAtMs) || checkedAtMs <= 0) throw Error()
    // Reuse the same event/age/compaction checks as a user-selected file.
    return { sessionId:id, status:'ok', contextTokens, contextWindow, totalTokens,
      startedAtMs, toolCalls, compactions, checkpoints, checkpointAtMs,
      quality:{score, grade, curve, observedAtMs, checkedAtMs} }
  }
}
