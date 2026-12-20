import { isId } from './events.mjs'

const historySetting = 'token-optimizer.gpt-ui.history.v1'
const historyPrefix = historySetting + '.'
const historyFields = ['contextTokens', 'contextWindow', 'totalTokens', 'inputTokens',
  'cachedInputTokens', 'outputTokens', 'reasoningOutputTokens']
const historyLifetime = 24 * 60 * 60 * 1000
const historyTime = n => Number.isSafeInteger(n) && n > 0 && n < 253402300800000

// Project live data onto a fixed schema. Never serialize the supplied object.
function usageRecord(source, observedAtMs) {
  if (!historyTime(observedAtMs) || !source || typeof source !== 'object' || Array.isArray(source)) return null
  const record = { observedAtMs }
  for (const field of historyFields) {
    const n = Object.hasOwn(source, field) ? source[field] ?? null : null
    if (n !== null && (!Number.isSafeInteger(n) || n < 0 || (field === 'contextWindow' && !n))) return null
    record[field] = n
  }
  return historyFields.some(k => k !== 'contextWindow' && record[k] !== null) ? record : null
}

function decodeUsage(raw) {
  if (typeof raw !== 'string' || raw.length > 512) return null
  try {
    const data = JSON.parse(raw)
    if (!Object.hasOwn(data, 'observedAtMs') || Object.keys(data).length !== historyFields.length + 1 ||
        !historyFields.every(k => Object.hasOwn(data, k))) return null
    return usageRecord(data, data.observedAtMs)
  } catch { return null }
}

export class UsageHistory {
  #storage
  constructor(storage) { this.#storage = storage }

  ownsKey(key) {
    return key === historySetting || (typeof key === 'string' && key.startsWith(historyPrefix))
  }

  enabled() {
    try { return this.#storage.getItem(historySetting) === '1' }
    catch { return false }
  }

  enable(value) {
    if (typeof value !== 'boolean') return false
    try {
      if (!value) {
        this.#storage.removeItem(historySetting)
        return this.clear()
      }
      if (!this.enabled()) {
        // Old records must not reappear after opt-out or a missing preference.
        if (!this.clear()) return false
        this.#storage.setItem(historySetting, '1')
      }
      return this.enabled()
    } catch { return false }
  }

  #keys() {
    const keys = []
    for (let i = 0, n = this.#storage.length; i < n; i++) {
      const key = this.#storage.key(i)
      if (typeof key === 'string' && key.startsWith(historyPrefix)) keys.push(key)
    }
    return keys
  }

  clear() {
    try {
      for (const key of this.#keys()) this.#storage.removeItem(key)
      return true
    } catch { return false }
  }

  // One key per thread. Recheck a candidate before pruning so a refresh
  // from another window does not get removed with an older snapshot.
  #prune(now, keyInUse) {
    const entries = this.#keys().map(key => {
      const raw = this.#storage.getItem(key)
      const data = isId(key.slice(historyPrefix.length)) && decodeUsage(raw)
      const age = now - data?.observedAtMs
      // Another window may have saved its thread after this call started.
      // Never return future data for the requested thread.
      const current = age >= 0 && age < historyLifetime
      const concurrent = key !== keyInUse && age < 0 && age > -historyLifetime
      return { key, raw, age:current || concurrent ? age : Infinity }
    })
    entries.sort((a, b) => a.age - b.age)
    for (const [i, {key, raw, age}] of entries.entries()) {
      if ((i >= 32 || age === Infinity) && this.#storage.getItem(key) === raw) this.#storage.removeItem(key)
    }
  }

  save(id, snapshot, now = Date.now()) {
    if (!isId(id) || !historyTime(now) || !this.enabled()) return false
    try {
      if (!snapshot || snapshot.fromFile || (snapshot.sessionId != null && snapshot.sessionId !== id)) return false
      // Non-usage activity must not extend an existing observation's lifetime.
      const at = snapshot.observedAtMs ?? snapshot.usageAtMs ?? snapshot.lastEventAtMs ?? now
      if (!historyTime(at) || at > now || now - at >= historyLifetime) return false
      const key = historyPrefix + id
      const old = decodeUsage(this.#storage.getItem(key))
      if (old && old.observedAtMs > at) return false
      const record = usageRecord(snapshot, at)
      if (!record) {
        // A compaction may arrive before the first live usage event.
        if (snapshot.contextTokens === null) this.#storage.removeItem(key)
        return false
      }
      const raw = JSON.stringify(record)
      this.#storage.setItem(key, raw)
      if (!this.enabled()) {
        this.#storage.removeItem(key)
        return false
      }
      this.#prune(now, key)
      return this.#storage.getItem(key) === raw
    } catch { return false }
  }

  read(id, now = Date.now()) {
    if (!isId(id) || !historyTime(now) || !this.enabled()) return null
    try {
      const key = historyPrefix + id
      this.#prune(now, key)
      const data = decodeUsage(this.#storage.getItem(key))
      const age = now - data?.observedAtMs
      return age >= 0 && age < historyLifetime ? data : null
    } catch { return null }
  }
}
