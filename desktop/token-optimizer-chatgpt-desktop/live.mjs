// The session tab uses the same validated snapshot as the composer. It has
// no access to the profile report, prompt text, other threads or host APIs.
function createLiveView(dialog) {
  const node = document.createElement('div')
  node.className = 'live'
  node.lang = 'de'
  const metrics = [
    ['fresh', 'Neue Eingabetoken'], ['cached', 'Wiederverwendete Eingabetoken'],
    ['output', 'Ausgabetoken'], ['reasoning', 'Davon Reasoning'],
    ['tools', 'Tool-Aufrufe'], ['compactions', 'Kompaktierungen'], ['age', 'Sitzungsalter'],
    ['branch', 'Branch beim Start'], ['quality', 'Kontextqualität'], ['saved', 'Gespart · gemessen'],
    ['estimated', 'Gespart · geschätzt'], ['checkpoints', 'Checkpoints']
  ]
  const gauges = [
    ['context', 'Kontextfenster'], ['reuse', 'Cache-Treffer'],
    ['five', '5-Stunden-Limit'], ['week', 'Wochenlimit']
  ]
  node.innerHTML = `<main>
    <div class="liveTitle"><h2>Aktueller Codex-Chat</h2><span data-value="source"></span></div>
    <div class="hero"><span>Token gesamt</span><strong data-value="total"></strong>
      <div class="split" hidden><div></div><div></div><div></div></div>
      <div class="legend"><span>Neue Eingabe</span><span>Cache</span><span>Ausgabe</span></div>
      <p data-value="summary"></p></div>
    <div class="gauges">${gauges.map(([key,label]) => `<div data-gauge="${key}">
      <div><span>${label}</span><b></b></div><div class="track"><div></div></div><small></small></div>`).join('')}</div>
    <dl>${metrics.map(([key,label]) => `<div><dt>${label}</dt><dd data-value="${key}"></dd></div>`).join('')}</dl>
    <div class="measurement">
      <div><strong>Qualitätsbewertung</strong>
        <p data-value="qualityInfo"></p>
        <small data-value="fileStatus" role="status"></small>
      </div>
      <button type="button" class="connect"></button>
    </div>
    <small>Cache-Treffer zählen zur Eingabe, Reasoning zur Ausgabe. Ohne passende Sitzungsmessung zählen Tools und Kompaktierungen ab Beobachtungsbeginn. „–“ steht für einen unbekannten Wert.</small>
    </main>`
  dialog.append(node)
  const fields = Object.fromEntries([...node.querySelectorAll('[data-value]')].map(el => [el.dataset.value, el]))
  const fmt = new Intl.NumberFormat('de-DE')
  const exact = n => count(n) == null ? dash : fmt.format(n)
  function meter(key, value, note, positive = false) {
    const el = node.querySelector('[data-gauge="' + key + '"]')
    el.hidden = key === 'five' && value == null
    el.querySelector('b').textContent = pct(value)
    el.querySelector('small').textContent = note
    const bar = el.querySelector('.track > div')
    bar.style.width = (value == null ? 0 : Math.min(value,100)) + '%'
    bar.style.background = positive || value < 70 ? 'var(--accent)' : value < 90 ? 'var(--bad)' : 'var(--warn)'
  }
  const connect = node.querySelector('.connect')
  function update(s, { parts, five, week, age, branch, score, fileStatus, fileLabel, liveQuality }) {
    connect.textContent = fileLabel
    const source = s.rememberedAtMs ? 'Gespeicherte Tokenwerte' : liveQuality && s.quality?.checkedAtMs
      ? 'Automatisch verbunden' : s.fromFile && !liveQuality ? 'Mit Messdatei'
      : s.working ? 'Codex arbeitet' : s.usageAtMs ? 'Live' : 'Warte auf Messdaten'
    const values = {
      source:source + (s.usageAtMs ? ' · ' + time(s.usageAtMs) : ''),
      total:exact(s.totalTokens), fresh:exact(parts.fresh), cached:exact(s.cachedInputTokens),
      output:exact(s.outputTokens), reasoning:exact(s.reasoningOutputTokens),
      summary:s.totalTokens == null ? 'Für diesen Chat liegt noch kein Gesamtstand vor.'
        : exact(s.inputTokens) + ' Eingabe · ' + exact(s.outputTokens) + ' Ausgabe',
      tools:exact(s.toolCalls), compactions:exact(s.compactions), age, branch,
      quality:score == null ? dash : (s.quality.curve ? '≈ ' : '') + score + ' / 100', saved:exact(s.measuredSavings),
      estimated:exact(s.estimatedSavings), checkpoints:exact(s.checkpoints),
      fileStatus:fileStatus || (s.quality?.startup ? 'Beim Start lokal für diesen Testchat ermittelt.' : ''),
      qualityInfo:score == null ? liveQuality
        ? 'Die Bewertung erscheint, sobald die lokale Messung zum aktuellen Tokenstand passt.'
        : s.fromFile
        ? 'Keine aktuelle Bewertung für diesen Kontext. Eine neue Auswertung ist erforderlich.'
        : 'Wähle Tokenstand.json oder die Messdatei dieses Chats. Die Datei bleibt lokal.'
        : (s.quality.curve ? 'Unkalibrierte Schätzung mit der GPT-5.5-Vergleichskurve. ' : '') +
          'Die Bewertung beschreibt die Ressourcennutzung des Kontexts' +
          (s.quality.observedAtMs ? ' am ' + time(s.quality.observedAtMs) : '') + '.'
    }
    for (const [key,value] of Object.entries(values)) fields[key].textContent = value
    const split = node.querySelector('.split')
    const counts = [parts.fresh, s.cachedInputTokens, s.outputTokens]
    split.hidden = !s.totalTokens || counts.some(n => count(n) == null) ||
      s.inputTokens + s.outputTokens !== s.totalTokens
    if (!split.hidden) counts.forEach((n, i) => { split.children[i].style.width = 100 * n / s.totalTokens + '%' })
    meter('context', s.contextPercent, exact(s.contextTokens) + ' von ' + exact(s.contextWindow) +
      (parts.pressure ? ' · ' + parts.pressure : ''))
    meter('reuse', parts.hitRate, exact(s.cachedInputTokens) + ' von ' + exact(s.inputTokens) + ' Eingabetoken', true)
    const reset = limit => !limit ? 'Noch kein Stand gemeldet'
      : limit.resetsAtMs ? 'Reset am ' + time(limit.resetsAtMs) : 'Reset unbekannt'
    meter('five', five?.percentUsed, reset(five))
    meter('week', week?.percentUsed, reset(week))
  }
  return {node, update, connect}
}
