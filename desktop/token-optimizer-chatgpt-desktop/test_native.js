// Only bundled into a disposable, offline, headless test image. No fake messages
// are ever dispatched to ChatGPT. The fixture is isolated from the app's DOM.
;(async function exerciseComponent() {
  if (location.origin !== 'app://-' || window !== window.top) return
  const fixture = document.createElement('div')
  const container = fixture.attachShadow({mode:'closed'})
  const composer = document.createElement('div')
  composer.dataset.codexComposerRoot = ''
  composer.dataset.composerPlacement = 'home'
  const parent = document.createElement('div')
  parent.dataset.aboveComposerPortal = 'true'
  const input = document.createElement('textarea')
  composer.append(parent, input)
  container.append(composer)
  document.body.append(fixture)
  const id = '00000000-0000-7000-8000-000000000001'
  const owner = {location:{origin:'https://test.invalid'}}
  const find = () => target(container.querySelectorAll(composerSelector))
  let band
  let check = 0
  const assert = ok => { check++; if (!ok) throw Error('check ' + check) }
  try {
    const home = find()
    assert(home?.home && home.parent === parent && home.id === null)
    band = mount(home)
    assert(band.host.shadowRoot.querySelector('.week b').textContent === '13 %')
    assert(!document.head.querySelector('meta[name="token-optimizer-limits"]'))
    assert(!document.head.querySelector('meta[name="token-optimizer-quality"]'))
    assert(band.host.shadowRoot.querySelector('.quality b').textContent === '–')
    const rect = band.host.getBoundingClientRect()
    assert(rect.height > 0 && rect.bottom <= input.getBoundingClientRect().top)
    assert(band.host.shadowRoot.querySelector('.bind').hidden)
    band.remove()
    parent.dataset.aboveComposerConversationId = id
    assert(find().id === null)
    composer.dataset.composerPlacement = 'thread'
    assert(find().id === id)
    band = mount(find())
    const ui = band.host.shadowRoot
    assert(ui.querySelector('.context b').textContent === '–')
    for (let i=0;i<30 && ui.querySelector('.quality b').textContent !== '≈ 83';i++)
      await new Promise(resolve => setTimeout(resolve, 50))
    assert(ui.querySelector('.quality b').textContent === '≈ 83')
    for (let i=1;i<=5;i++) {
      const data = {type:'mcp-notification',hostId:'local',method:'thread/tokenUsage/updated',
        params:{threadId:id,tokenUsage:{last:{totalTokens:1000*i},modelContextWindow:10000,total:{totalTokens:99000}}}}
      assert(sessions.receive({source:owner,origin:owner.location.origin,ports:[],data}, owner))
      band.draw()
    }
    assert(ui.querySelector('.context b').textContent === '50 %')
    assert(ui.querySelector('.quality b').textContent === '–')
    assert(ui.querySelector('.pet svg'))
    // The test launcher changes a signed local data record without any
    // picker, live account, additional model request or renderer reload.
    for (let i=0;i<100 && ui.querySelector('.quality b').textContent !== '≈ 89';i++)
      await new Promise(resolve => setTimeout(resolve, 100))
    assert(ui.querySelector('.quality b').textContent === '≈ 89')
    assert(ui.querySelector('.sessionFacts').textContent.includes('17 Tool-Aufrufe'))
    assert(ui.querySelector('.note').textContent.includes('automatisch verbunden'))
    assert(ui.querySelector('.tip').textContent.includes('automatisch verbunden'))
    ui.querySelector('.toggle').click()
    assert(!ui.querySelector('.details').hidden)
    ui.querySelector('.slim').click()
    assert(band.host.hasAttribute('data-compact'))
    assert(ui.querySelector('.quality b').textContent === '≈ 89')
    for (const width of [320, 660, 740]) {
      fixture.style.width = width + 'px'
      const rect = band.host.getBoundingClientRect()
      assert(rect.height > 0 && rect.bottom <= input.getBoundingClientRect().top)
      assert(ui.querySelector('header').scrollWidth <= width)
      for (const selector of ['.week b','.week .label','.cache b','.cache .label','.quality .label','.context b']) {
        const gauge = ui.querySelector(selector).getBoundingClientRect()
        assert(gauge.width > 0 && gauge.height > 0 && gauge.right <= rect.right)
      }
    }
    ui.querySelector('.slim').click()
    assert(ui.querySelector('.quality b').textContent === '≈ 89')
    assert(ui.querySelector('.headline').textContent.includes('99.000 Token gesamt'))
    ui.querySelector('.week').click()
    assert(ui.querySelector('.factBody').textContent.includes('verbleiben'))
    ui.querySelector('.context').click()
    assert(ui.querySelector('.factBody').textContent.includes('5.000 von 10.000'))
    assert(ui.querySelectorAll('.mark[aria-expanded=true]').length === 1)
    ui.querySelector('.cache').click()
    assert(ui.querySelector('.factNote').textContent.includes('Ablaufzeit'))
    ui.querySelector('.quality').click()
    assert(ui.querySelector('#fact-title').textContent.includes('Kontextqualität'))
    ui.querySelector('.assessment').click()
    assert(ui.activeElement === ui.querySelector('.live .connect'))
    ui.querySelector('.close').click()
    ui.querySelector('.dashboard').click()
    assert(ui.querySelector('dialog').open)
    assert(ui.querySelector('.live [data-gauge=context] b').textContent === '50 %')
    assert(ui.querySelector('.live [data-gauge=five]').hidden)
    assert(ui.querySelector('.live [data-value=total]').textContent === '99.000')
    assert(!ui.querySelector('.panel'))
    ui.querySelector('.reportTab').click()
    const panel = ui.querySelector('.panel').shadowRoot
    const inputFile = panel.querySelector('#to-local')
    const transfer = new DataTransfer()
    const data = {runtime:'codex',version:'isolated-test',snapshot:{totals:{estimated_total:4711},components:{}},audit:{}}
    transfer.items.add(new File([JSON.stringify(data)], 'dashboard.json', {type:'application/json'}))
    inputFile.files = transfer.files
    inputFile.dispatchEvent(new Event('change'))
    await new Promise(resolve => setTimeout(resolve, 600))
    assert(!panel.querySelector('#to-start'))
    assert(panel.querySelector('#footer-version').textContent === 'visolated-test')
    const links = [...panel.querySelectorAll('.nav-item')]
    assert(links.length === 11)
    ui.querySelector('.sessionTab').click()
    assert(!ui.querySelector('.live').hidden)
    ui.querySelector('.reportTab').click()
    assert(!ui.querySelector('.panel').hidden)
    for (const link of links) {
      link.click()
      const tab = panel.querySelector('#view-' + link.dataset.view + '.active')
      assert(tab && !tab.querySelector('[id^="render-err-"]'))
    }
    console.info('token-optimizer: offline panel ready')
    ui.querySelector('.close').click()
    assert(!ui.querySelector('.panel,.live') && !ui.querySelector('dialog').open)
    const snapshot = {sessionId:id,status:'ok',quality:{score:82,curve:'astra-proxy'}}
    const measurement = new DataTransfer()
    measurement.items.add(new File([JSON.stringify(snapshot)], 'Tokenstand.json', {type:'application/json'}))
    const picker = ui.querySelector('.metrics')
    picker.files = measurement.files
    await picker.onchange({target:picker})
    for (let i=0;i<30 && ui.querySelector('.quality b').textContent !== '≈ 82';i++)
      await new Promise(resolve => setTimeout(resolve, 50))
    assert(ui.querySelector('.quality b').textContent === '≈ 82')
    ui.querySelector('.dashboard').click()
    assert(ui.querySelector('.live [data-value=quality]').textContent === '≈ 82 / 100')
    assert(ui.querySelector('.live .connect').textContent === 'Messdatei trennen')
    ui.querySelector('.live .connect').click()
    assert(ui.querySelector('.live [data-value=quality]').textContent === '≈ 89 / 100')
    assert(ui.querySelector('.live .connect').textContent === 'Andere Messdatei wählen')
    assert(ui.querySelector('.live [data-gauge=context] b').textContent === '50 %')
    assert(ui.querySelector('.live [data-value=checkpoints]').textContent === '3')
    assert(ui.querySelector('.live [data-value=tools]').textContent === '17')
    assert(ui.querySelector('.live [data-value=age]').textContent !== '–')
    ui.querySelector('.close').click()
    // Both records have identical comparison counters. Only the matching
    // thread may supply a score, even on a remount without host messages.
    for (const [suffix, expected, tools] of [['2','≈ 78',2],['3','–',null],['1','≈ 89',17]]) {
      band.remove()
      parent.dataset.aboveComposerConversationId = id.slice(0,-1) + suffix
      band = mount(find())
      const current = band.host.shadowRoot
      for (let i=0;i<30 && current.querySelector('.quality b').textContent !== expected;i++)
        await new Promise(resolve => setTimeout(resolve, 50))
      if (!tools) await new Promise(resolve => setTimeout(resolve, 150))
      assert(current.querySelector('.quality b').textContent === expected)
      const facts = current.querySelector('.sessionFacts')
      assert(tools ? facts.textContent.includes(tools + ' Tool-Aufrufe') : facts.hidden)
    }
    const report = (method,params) => {
      const data = {type:'mcp-notification',hostId:'local',method,params:{threadId:id,turnId:'one',...params}}
      assert(sessions.receive({source:owner,origin:owner.location.origin,ports:[],data}, owner))
      band.draw()
    }
    const restored = band.host.shadowRoot
    restored.querySelector('.context').click()
    const boundary = {item:{type:'contextCompaction',id:'boundary'}}
    report('item/started',boundary)
    report('thread/tokenUsage/updated',{tokenUsage:{
      last:{totalTokens:2900},modelContextWindow:10000,total:{totalTokens:100000}}})
    report('thread/tokenUsage/updated',{tokenUsage:{
      last:{inputTokens:0,outputTokens:0,totalTokens:1450},modelContextWindow:10000,total:{totalTokens:100000}}})
    assert(restored.querySelector('.context b').textContent === '–')
    report('item/completed',boundary)
    assert(restored.querySelector('.comparison').hidden)
    assert(restored.querySelector('.quality b').textContent === '–')
    report('thread/tokenUsage/updated',{tokenUsage:{
      last:{totalTokens:2000},modelContextWindow:10000,total:{totalTokens:101000}}})
    assert(!restored.querySelector('.comparison').hidden)
    assert(restored.querySelector('.change span').textContent === '3.000 Token weniger')
    assert(restored.querySelector('.quality b').textContent === '–')
    for (const id of ['one','two','three']) {
      report('item/completed',{item:{id,type:'commandExecution',status:'failed'}})
    }
    assert(restored.querySelector('.advice strong').textContent === 'Mögliche Schleife')
    report('item/completed',{item:{id:'four',type:'commandExecution',status:'completed'}})
    assert(restored.querySelector('.advice').hidden)
    for (const [cached,total] of [[1800,103000],[200,105000]]) {
      report('thread/tokenUsage/updated',{tokenUsage:{last:{inputTokens:2000,outputTokens:5,
        cachedInputTokens:cached},modelContextWindow:10000,total:{totalTokens:total}}})
    }
    restored.querySelector('.cache').click()
    assert(restored.querySelector('.factNote').textContent.includes('10 % · davor 90 %'))
    assert(restored.querySelector('.advice strong').textContent === 'Weniger Cache-Treffer')
    console.info('token-optimizer: component checks passed')
  } finally {
    band?.remove()
    fixture.remove()
  }
})().catch(e => console.error('token-optimizer: component checks failed ' + e.message))
