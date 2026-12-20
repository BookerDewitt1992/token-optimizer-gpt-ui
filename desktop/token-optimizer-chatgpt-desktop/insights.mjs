// Display policy for already validated thread data and non-expired account
// windows. No host commands, file access or prompts in these helpers.
const digits = new Intl.NumberFormat('de-DE')
export const exactTokens = n => Number.isSafeInteger(n) && n >= 0 ? digits.format(n) : '–'

export function sessionSavings(s) {
  // A measured figure may overlap the estimate. Never add them together.
  return [[s.measuredSavings, 'gemessen'], [s.estimatedSavings, 'geschätzt']]
    .filter(([n]) => Number.isSafeInteger(n) && n >= 0)
    .map(([n, label]) => exactTokens(n) + ' ' + label).join(' · ')
}

// The desktop ladder warns at 90 % of a limit and below grade B. Codex
// additionally reports context pressure, independently of the quality grade.
export function bandHeadline(s, { chat, home, id, five, week, score }) {
  const calm = (title, detail = '') => ({ tone:'normal', title, detail })
  const alert = (title, tone = 'warn') => ({ tone, title, detail:'' })
  if (chat) return calm('ChatGPT', 'Keine lokalen Codex-Messwerte')
  if (!id && !home) return calm('Codex', 'Chat nicht zugeordnet')
  if (s.waitingOn === 'approval') return alert('Codex wartet auf deine Freigabe')
  if (s.waitingOn === 'input') return alert('Codex wartet auf deine Eingabe')
  if (s.pose === 'error') return alert('Codex hat einen Fehler gemeldet', 'bad')
  if (s.pose === 'compact') return calm('Codex fasst den Kontext zusammen')
  const buckets = [[five, '5-Stunden-Limit'], [week, 'Wochenlimit']]
  for (const [v,label] of buckets) if (v?.percentUsed >= 100) return alert(label + ' erreicht', 'bad')
  for (const [v,label] of buckets) if (v?.percentUsed >= 90)
    return alert(label + ' zu ' + Math.floor(v.percentUsed) + ' % verbraucht', 'bad')
  if (home) return calm('Neuer Codex-Chat', 'Warte auf erste Messwerte')
  if (s.contextPercent >= 85) return alert('Kontext fast voll · Kompaktierung prüfen',
    s.contextPercent >= 95 ? 'bad' : 'warn')
  if (score != null && score < 70) return alert('Kontextqualität niedrig · Details zur Bewertung öffnen')
  const savings = sessionSavings(s)
  if (savings) return calm('Token gespart', savings)
  if (s.totalTokens != null) return calm(exactTokens(s.totalTokens) + ' Token gesamt',
    s.rememberedAtMs ? 'Gespeicherter Stand' : s.working ? 'Codex arbeitet' : '')
  return calm(s.working ? 'Codex arbeitet' : 'Warte auf Messwerte für diesen Chat')
}

export function quotaInfo(quota, now, formattedReset) {
  if (!quota) return 'Codex hat noch keinen gültigen Stand für dieses Zeitfenster gemeldet.'
  const remaining = Math.max(0, 100 - quota.percentUsed)
  const left = remaining > 0 && remaining < 1 ? 'Unter 1' : String(Math.floor(remaining))
  const text = left + ' % verbleiben für das Konto. '
  if (!quota.resetsAtMs) return text + 'Der Zeitpunkt der Rücksetzung ist unbekannt.'
  const minutes = Math.ceil((quota.resetsAtMs - now) / 60000)
  const h = Math.floor(minutes / 60)
  const span = h >= 24 ? Math.floor(h / 24) + ' Tg. ' + h % 24 + ' Std.'
    : (h ? h + ' Std. ' : '') + minutes % 60 + ' Min.'
  return text + 'Reset am ' + formattedReset + ' (in ' + span + ').'
}
