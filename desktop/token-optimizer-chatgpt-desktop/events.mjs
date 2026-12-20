// Passive display adapter for the v2 schema shipped in 26.1215.40051.
// Neither received messages nor imported measurements authorize an action.
export const isId = id => typeof id === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(id)
const count = n => Number.isSafeInteger(n) && n >= 0 ? n : null
const text = s => typeof s === 'string' && /^[\p{L}\p{N}_.\/-]{1,96}$/u.test(s) ? s : null
const epoch = s => count(s) && s < 253402300800 ? s * 1000 : null
const epochMs = ms => count(ms) && ms < 253402300800000 ? ms : null
const percentUsed = n => Number.isFinite(n) && n >= 0 ? n : null
const usageFields = ['totalTokens', 'inputTokens', 'outputTokens', 'cachedInputTokens']
const tools = new Set(['commandExecution', 'fileChange', 'mcpToolCall', 'dynamicToolCall',
  'collabAgentToolCall', 'webSearch', 'imageView', 'imageGeneration'])
const methods = new Set(['thread/started', 'thread/tokenUsage/updated', 'turn/started',
  'turn/completed', 'item/completed', 'thread/compacted'])

function limit(bucket, minutes, now) {
  const part = [bucket?.primary, bucket?.secondary].find(v =>
    v?.windowDurationMins === minutes && percentUsed(v.usedPercent) !== null)
  return part ? { percentUsed: part.usedPercent, resetsAtMs: epoch(part.resetsAt), observedAtMs: now } : null
}

export function visibleLimit(v, now) {
  return percentUsed(v?.percentUsed) !== null &&
    (v.resetsAtMs == null || epochMs(v.resetsAtMs) > now) ? v : null
}

// JSON files are untrusted even after the user picks a matching filename.
// Accept only known scalar fields. Use counts to derive fill, never an
// unverified percentage, reminder text, action or cache TTL from the file.
function fromMeasurement(file, id) {
  if (file?.sessionId !== id || !['ok', 'partial'].includes(file.status)) return null
  const saved = { status: file.status, branch: text(file.branch),
    working: typeof file.working === 'boolean' ? file.working : null,
    contextWindow: count(file.contextWindow) || null, contextTokens: count(file.contextTokens) }
  for (const k of [...usageFields, 'compactions', 'toolCalls', 'checkpoints', 'measuredSavings', 'estimatedSavings']) {
    saved[k] = count(file[k])
  }
  for (const k of ['lastEventAtMs', 'startedAtMs', 'checkpointAtMs']) saved[k] = epochMs(file[k])
  const q = file.quality
  saved.quality = Number.isFinite(q?.score) && q.score >= 0 && q.score <= 100
    ? { score:q.score, grade:['S','A','B','C','D','F'].includes(q.grade) ? q.grade : null,
        observedAtMs:epochMs(q.observedAtMs) } : null
  for (const k of ['fiveHour', 'week']) {
    const v = file[k]
    saved[k] = percentUsed(v?.percentUsed) !== null && (v.resetsAtMs == null || epochMs(v.resetsAtMs))
      ? { percentUsed:v.percentUsed, resetsAtMs:epochMs(v.resetsAtMs), observedAtMs:epochMs(v.observedAtMs) } : null
  }
  return saved
}

export class Sessions {
  #threads = new Map()
  #limits = null
  #record(id) {
    const record = this.#threads.get(id) ?? { live: {}, seen: new Set() }
    this.#threads.delete(id)
    if (this.#threads.size >= 32) this.#threads.delete(this.#threads.keys().next().value)
    this.#threads.set(id, record)
    return record
  }

  // Reject other frames, MessagePorts, remote hosts and unrelated message types.
  receive(event, owner, now = Date.now()) {
    if (event.source !== owner || event.origin !== owner.location.origin || event.ports?.length !== 0) return false
    const m = event.data
    if (m?.hostId !== 'local' || m.type !== 'mcp-notification') return false
    const { method, params: p } = m
    if (method === 'account/updated' || method === 'account/login/completed') {
      this.#threads.clear()
      this.#limits = null
      return true
    }
    if (method === 'account/rateLimits/updated') {
      const bucket = p?.rateLimits
      if (!bucket || typeof bucket !== 'object' || Array.isArray(bucket) ||
          (bucket.limitId != null && bucket.limitId !== 'codex')) return false
      this.#limits = { at:now, fiveHour:limit(bucket, 300, now), week:limit(bucket, 10080, now) }
      return true
    }
    if (!methods.has(method)) return false
    const id = method === 'thread/started' ? p?.thread?.id : p?.threadId
    if (!isId(id)) return false
    let tag, compact
    if (method === 'item/completed' || method === 'thread/compacted') {
      compact = method === 'thread/compacted' || p.item?.type === 'contextCompaction'
      if (!compact && !tools.has(p.item?.type)) return false
      // New and deprecated compaction signals refer to the same turn.
      const key = text(compact ? p.turnId : p.item.id)
      if (!key) return false
      tag = (compact ? 'compact/' : 'tool/') + key
    }
    if (method === 'thread/tokenUsage/updated' && (!p.tokenUsage?.last || !p.tokenUsage.total)) return false
    const record = this.#record(id)
    const { live, seen } = record
    switch (method) {
      case 'thread/started':
        live.branch = text(p.thread.gitInfo?.branch)
        live.startedAtMs = epoch(p.thread.createdAt)
        break
      case 'thread/tokenUsage/updated': {
        const u = p.tokenUsage
        live.contextTokens = count(u.last.totalTokens)
        live.contextWindow = count(u.modelContextWindow) || null
        for (const k of usageFields) live[k] = count(u.total[k])
        record.contextAt = record.totalAt = now
        break
      }
      case 'turn/started':
      case 'turn/completed':
        live.working = method === 'turn/started'
        record.workingAt = now
        break
      case 'item/completed':
      case 'thread/compacted': {
        if (seen.has(tag)) return false
        if (seen.size >= 2048) seen.delete(seen.values().next().value)
        seen.add(tag)
        if (compact) {
          live.compactions = (live.compactions ?? 0) + 1
          live.contextTokens = null
          record.contextAt = now
        } else live.toolCalls = (live.toolCalls ?? 0) + 1
        break
      }
    }
    live.lastEventAtMs = now
    return true
  }

  snapshot(id, file = null) {
    if (!isId(id)) return {}
    const record = this.#threads.get(id)
    const live = record?.live || {}
    const saved = fromMeasurement(file, id)
    const values = { ...saved, ...live }
    for (const key of ['fiveHour', 'week']) {
      // A newer account snapshot may explicitly remove a previous window.
      if (this.#limits && this.#limits.at >= (saved?.[key]?.observedAtMs ?? 0)) {
        const v = this.#limits[key]
        values[key] = v && { ...v }
      }
    }
    if (saved) {
      // Never add a partial live count to an overlapping rollout.
      for (const key of ['compactions', 'toolCalls']) {
        if (saved[key] !== null) values[key] = saved[key]
      }
      // A recent tool or turn event must not make old token data look fresh.
      const at = saved.lastEventAtMs ?? 0
      if (at > (record?.contextAt ?? 0)) {
        values.contextTokens = saved.contextTokens
        values.contextWindow = saved.contextWindow
      }
      if (at > (record?.totalAt ?? 0)) for (const k of usageFields) values[k] = saved[k]
      if (at > (record?.workingAt ?? 0)) values.working = saved.working
      if (at > (live.lastEventAtMs ?? 0)) values.lastEventAtMs = at
      values.branch ??= saved.branch
      values.startedAtMs ??= saved.startedAtMs
    }
    values.contextPercent = values.contextTokens != null && values.contextWindow
      ? values.contextTokens / values.contextWindow * 100 : null
    return { ...values, sessionId: id, fromFile: !!saved }
  }
}
