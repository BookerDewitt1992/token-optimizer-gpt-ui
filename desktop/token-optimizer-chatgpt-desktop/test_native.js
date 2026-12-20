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
    for (let i=1;i<=5;i++) {
      const data = {type:'mcp-notification',hostId:'local',method:'thread/tokenUsage/updated',
        params:{threadId:id,tokenUsage:{last:{totalTokens:1000*i},modelContextWindow:10000,total:{totalTokens:99000}}}}
      assert(sessions.receive({source:owner,origin:owner.location.origin,ports:[],data}, owner))
      band.draw()
    }
    assert(ui.querySelector('.context b').textContent === '50 %')
    assert(ui.querySelector('.pet svg'))
    ui.querySelector('.toggle').click()
    assert(!ui.querySelector('.details').hidden)
    for (const width of [320, 740]) {
      fixture.style.width = width + 'px'
      const rect = band.host.getBoundingClientRect()
      assert(rect.height > 0 && rect.bottom <= input.getBoundingClientRect().top)
      assert(ui.querySelector('header').scrollWidth <= width)
    }
    ui.querySelector('.dashboard').click()
    assert(ui.querySelector('dialog').open)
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
    for (const link of links) {
      link.click()
      const tab = panel.querySelector('#view-' + link.dataset.view + '.active')
      assert(tab && !tab.querySelector('[id^="render-err-"]'))
    }
    console.info('token-optimizer: offline panel ready')
    ui.querySelector('.close').click()
    await new Promise(resolve => setTimeout(resolve, 200))
    assert(!ui.querySelector('.panel'))
    console.info('token-optimizer: component checks passed')
  } finally {
    band?.remove()
    fixture.remove()
  }
})().catch(e => console.error('token-optimizer: component checks failed ' + e.message))
