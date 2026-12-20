// Exercise the packaged UI against the verified DOM contract, not a signed-in chat.
const { firefox } = require('playwright')
const { execFileSync } = require('node:child_process')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const assert = require('node:assert/strict')
const A = '01931a8d-4c92-724a-b63e-432faa7a21dc'
const B = '01931a8d-4c92-724a-b63e-432faa7a21dd'
const root = '[data-token-optimizer]'
const portal = '[data-above-composer-portal]'
const html = `<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><style>
body{margin:12px auto;width:calc(100% - 24px);max-width:820px} textarea{display:block;width:95%;height:48px}
[data-above-composer-portal]{display:grid} [data-above-composer-portal]:empty,.loading{display:none}
</style>
<script defer src="/band.js"></script></head><body>
<div data-codex-composer-root data-composer-placement="home" class="loading">
<div data-above-composer-portal></div>
<div data-utility>This computer · Choose project</div>
<textarea aria-label="Testeingabe"></textarea></div></body></html>`

// A change of display mode and a new token sample are independent. Even
// two different samples may both round to the same context percentage.
async function checkQualityModes(context, opts, errors) {
  const page = await context.newPage()
  page.setDefaultTimeout(4500)
  page.on('pageerror', e => errors.push(e.message))
  // Keep the new thread separate from the history of the two test windows.
  const sessionId = '01931a8d-4c92-724a-b63e-432faa7a21de'
  const initial = {sessionId,contextTokens:14100,contextWindow:200000,totalTokens:35000,
    quality:{score:92,grade:'S',curve:'astra-proxy',observedAtMs:Date.now()}}
  const meta = execFileSync('python3',['-B','-c',
    'import renderer_package as r,json,sys; print(r.quality_meta(json.loads(sys.argv[1])).decode())',
    JSON.stringify(initial)], opts)
  const fixture = html.replace('</head>',meta+'</head>')
    .replace('data-composer-placement="home" class="loading"', 'data-composer-placement="thread"')
    .replace('<div data-above-composer-portal>',`<div data-above-composer-portal data-above-composer-conversation-id="${sessionId}">`)
  await page.route('https://optimizer.test/quality', route =>
    route.fulfill({ contentType:'text/html', body:fixture }))
  await page.setViewportSize({width:684,height:680})
  await page.emulateMedia({colorScheme:'dark'})
  await page.goto('https://optimizer.test/quality')
  const band = page.locator(root)
  const top = band.locator('.quality b')
  const detail = band.locator('.details dt:text-is("Qualität") + dd')
  const toggle = band.locator('.slim')
  const usage = sample => page.evaluate(s => {
    window.dispatchEvent(new MessageEvent('message', { source:window, origin:location.origin,
      data:{type:'mcp-notification',hostId:'local',method:'thread/tokenUsage/updated',
        params:{threadId:s.sessionId,tokenUsage:{modelContextWindow:s.contextWindow,
          last:{totalTokens:s.contextTokens},total:{totalTokens:s.totalTokens}}}} }))
  },sample)
  async function verify(compact, grade, value) {
    if (await toggle.getAttribute('aria-pressed') !== String(compact)) await toggle.click()
    assert.equal(await toggle.getAttribute('aria-pressed'),String(compact))
    assert.equal(await band.evaluate(el => el.hasAttribute('data-compact')),compact)
    assert.equal(await band.locator('.context b').textContent(),'7 %')
    assert.equal(await band.locator('.quality i').textContent(),grade)
    for (const field of [top,detail]) {
      assert.equal(await field.textContent(),value)
      assert.ok(await field.isVisible())
    }
  }
  await usage(initial)
  await top.getByText('≈ 92').waitFor()
  assert.equal((await band.boundingBox()).width,660)
  if (await toggle.isHidden()) await band.locator('.toggle').click()
  await verify(true,'S','≈ 92')
  await verify(false,'S','≈ 92')
  assert.match(await band.locator('.note').textContent(),/beim Start/)
  const next = {...initial,contextTokens:14800,totalTokens:51000}
  await usage(next)
  await verify(false,'?','–')
  await verify(true,'?','–')
  await page.evaluate(s => {
    const now = Date.now()
    const quality = {score:85,grade:'A',curve:'astra-proxy',observedAtMs:now,checkedAtMs:now}
    const file = new File([JSON.stringify({...s,status:'ok',quality})], s.sessionId+'.json')
    window.showOpenFilePicker = async () => [{ getFile: async () => file }]
  },next)
  await band.locator('.bind').click()
  await top.getByText('≈ 85').waitFor()
  await verify(true,'A','≈ 85')
  await verify(false,'A','≈ 85')
  assert.equal(await band.locator('.bind').textContent(),'Messdatei trennen')
  assert.match(await band.locator('.note').textContent(),/Lokale Messdatei/)
  await page.close()
}

async function check() {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'optimizer-band-'))
  let browser
  try {
    const env = { HOME:temp, PATH:'/usr/bin:/bin', TMPDIR:temp, XDG_RUNTIME_DIR:temp, LANG:'C.UTF-8' }
    const opts = {cwd:__dirname, env, encoding:'utf8', stdio:['ignore','pipe','pipe']}
    const script = execFileSync('python3', ['-B','-c','import renderer_package as r;print(r.assets()[r.BAND].decode())'],opts)
    const guard = "location.protocol === 'app:' && location.host === '-'"
    assert.ok(script.includes(guard))
    browser = await firefox.launch({headless:true,env})
    const context = await browser.newContext({ viewport:{width:910,height:680}, serviceWorkers:'block' })
    const page = await context.newPage()
    const errors = []
    const requests = []
    page.on('pageerror', e => errors.push(e.message))
    await context.route('**/*', route => {
      const url = new URL(route.request().url())
      if (url.origin !== 'https://optimizer.test') {
        requests.push(url.href)
        return route.abort()
      }
      if (url.pathname === '/band.js') return route.fulfill({ contentType:'application/javascript',
        body:script.replace(guard, "location.origin === 'https://optimizer.test'") })
      if (url.pathname === '/') return route.fulfill({ contentType:'text/html', body:html })
      return route.abort()
    })
    page.setDefaultTimeout(4500)
    await page.goto('https://optimizer.test/')
    const send = (method,params) => page.evaluate(([method,params]) => {
      window.dispatchEvent(new MessageEvent('message', { source:window, origin:location.origin,
        data:{type:'mcp-notification',hostId:'local',method,params} }))
    }, [method,params])
    const usage = (threadId,n) => send('thread/tokenUsage/updated',{threadId,tokenUsage:{
      modelContextWindow:200000,last:{totalTokens:n},total:{totalTokens:810250,inputTokens:770000,cachedInputTokens:612000,outputTokens:40250,reasoningOutputTokens:520}
    }})
    const locator = s => page.locator(root + ' ' + s)
    const field = s => locator(s).textContent()
    const composer = page.locator('[data-codex-composer-root]')
    await page.waitForFunction(() => document.readyState === 'complete')
    assert.equal(await page.locator(root).count(),0)
    await composer.evaluate(n => n.classList.remove('loading'))
    await locator('.context b').waitFor()
    await page.evaluate(() => window.dispatchEvent(new MessageEvent('message', {
      source:window, origin:location.origin, data:{hostId:'local',type:'mcp-response',message:{id:5,result:{
        rateLimits:{limitId:'codex',secondary:{windowDurationMins:10080,usedPercent:21}}
      }}}
    })))
    assert.equal(await field('.week b'),'21 %')
    assert.equal(await field('.context b'),'–')
    const band = await page.locator(root).boundingBox()
    const utility = await page.locator('[data-utility]').boundingBox()
    assert.ok(band.height > 0 && band.y + band.height <= utility.y)
    await locator('.toggle').click()
    assert.match(await field('.tip'), /Neuer Codex-Chat/)
    assert.ok(await locator('.bind').isHidden())
    assert.ok(await locator('.fresh').isHidden())
    await locator('.toggle').click()
    await page.locator(portal).evaluate((n,a) => n.dataset.aboveComposerConversationId=a,A)
    await usage(A,100000)
    assert.equal(await field('.context b'),'–')
    await composer.evaluate(n => n.dataset.composerPlacement='thread')
    assert.equal(await field('.context b'),'50 %')
    assert.equal(await field('.week b'),'21 %')
    await composer.evaluate(n => n.dataset.composerPlacement='home')
    assert.equal(await field('.context b'),'–')
    await composer.evaluate(n => n.dataset.composerPlacement='panel')
    await page.locator(root).waitFor({state:'detached'})
    await composer.evaluate(n => {
      n.firstElementChild.dataset.aboveComposerProgressContent=''
      n.dataset.composerPlacement='home'
    })
    assert.equal(await page.locator(root).count(),0)
    await composer.evaluate(n => {
      delete n.firstElementChild.dataset.aboveComposerProgressContent
      n.dataset.composerPlacement='thread'
    })
    await send('account/updated',{})
    assert.equal(await field('.context b'),'–')
    assert.equal(await page.locator(root).count(),1)
    assert.equal(await page.locator(root).evaluate(n => getComputedStyle(n).position), 'static')
    await page.locator('body > div > textarea').fill('Eingabe bleibt unverändert')
    await send('thread/started',{thread:{id:A,createdAt:Math.round(Date.now()/1000)-4080,gitInfo:{branch:'feature/test'}}})
    await send('turn/started',{threadId:A})
    for (let i=1;i<=20;i++) await usage(A,6200*i)
    await usage(B,20000)
    await send('account/rateLimits/updated',{rateLimits:{limitId:'codex',
      primary:{windowDurationMins:300,usedPercent:36,resetsAt:Math.round(Date.now()/1000)+3000},
      secondary:{windowDurationMins:10080,usedPercent:17,resetsAt:Math.round(Date.now()/1000)+98000}}})
    assert.equal(await field('.context b'),'62 %')
    assert.equal(await field('.five b'),'36 %')
    assert.equal(await field('.week b'),'17 %')
    assert.equal(await field('.cache b'),'79 %')
    assert.equal(await page.evaluate(() => document.activeElement.tagName), 'TEXTAREA')
    assert.match(await field('.headline'), /810.250 Token gesamt/)
    assert.ok(!/gespart/i.test(await field('.headline')))
    // The host and the browser clipboard stay untouched.
    await page.evaluate(() => Object.defineProperty(navigator,'clipboard',{
      configurable:true, value:{writeText: async t => { window.copiedForTest = t }}
    }))
    await locator('.context').click()
    assert.match(await field('.factBody'), /124.000 von 200.000/)
    await usage(A,180000)
    assert.match(await field('.factBody'), /180.000 von 200.000/)
    assert.match(await field('.headline'),/Kontext fast voll/)
    await locator('.compactCopy').click()
    assert.equal(await page.evaluate(() => window.copiedForTest), '/compact')
    await usage(A,124000)
    await locator('.cache').click()
    assert.equal(await locator('.mark[aria-expanded=true]').count(),1)
    assert.equal(await locator('.context').getAttribute('aria-expanded'),'false')
    assert.match(await field('.factBody'),/612.000 von 770.000/)
    assert.ok(await locator('.compactCopy').isHidden())
    await locator('.cache').press('Escape')
    assert.ok(await locator('#explanation').isHidden())
    assert.ok(await locator('.cache').evaluate(el => el.matches(':focus')))
    await locator('.week').click()
    assert.match(await field('.factBody'),/83 %.*Reset/)
    await locator('.week').click()
    assert.ok(await locator('#explanation').isHidden())
    await locator('.five').click()
    assert.match(await field('.factBody'),/64 %.*Reset/)
    await locator('.toggle').click()
    await send('account/rateLimits/updated',{rateLimits:{limitId:'codex',
      primary:{windowDurationMins:10080,usedPercent:25,resetsAt:Math.round(Date.now()/1000)+98000}}})
    assert.ok(await locator('.five').isHidden())
    assert.ok(await locator('#explanation').isHidden())
    assert.equal(await field('.week b'),'25 %')
    assert.equal(await locator('.remember').getAttribute('aria-pressed'),'false')
    await locator('.remember').click()
    await locator('.dashboard').click()
    assert.equal(await field('.live [data-value="fresh"]'),'158.000')
    assert.equal(await field('.live [data-value="reasoning"]'),'520')
    assert.equal(await field('.live [data-value="total"]'),'810.250')
    assert.equal(await field('.live [data-gauge=context] b'),'62 %')
    assert.ok(await locator('.live [data-gauge=five]').isHidden())
    assert.ok(await locator('.live .split').isVisible())
    await usage(B,30000)
    assert.equal(await field('.live [data-gauge=context] b'),'62 %')
    await send('thread/status/changed',{threadId:B,status:{type:'active',activeFlags:['waitingOnApproval']}})
    assert.notEqual(await locator('.pet').getAttribute('data-pose'),'ask')
    await send('thread/status/changed',{threadId:A,status:{type:'active',activeFlags:['waitingOnUserInput']}})
    assert.equal(await locator('.pet').getAttribute('data-pose'),'ask')
    assert.match(await field('.headline'),/deine Eingabe/)
    for (const threadId of [A,B]) {
      await send('thread/status/changed',{threadId,status:{type:'active',activeFlags:[]}})
    }
    await usage(A,62000)
    assert.equal(await field('.live [data-gauge=context] b'),'31 %')
    if (process.env.GPT_UI_SHOTS) {
      await page.screenshot({path:path.join(temp,'live.png')})
      console.log('Live-Testbild', temp)
    }
    await locator('.reportTab').click()
    await locator('#to-start').waitFor()
    await locator('.sessionTab').click()
    await locator('.live').waitFor()
    await locator('.close').click()
    await locator('.live').waitFor({state:'detached'})
    const other = await context.newPage()
    other.setDefaultTimeout(4500)
    other.on('pageerror', e => errors.push(e.message))
    const enter = async id => {
      await other.goto('https://optimizer.test/')
      await other.locator('[data-codex-composer-root]').evaluate((n,id) => {
        n.classList.remove('loading')
        n.dataset.composerPlacement='thread'
        n.firstElementChild.dataset.aboveComposerConversationId=id
      },id)
    }
    const otherFill = other.locator(root+' .context b')
    await enter(B)
    await otherFill.getByText('15 %').waitFor()
    assert.ok(await other.locator(root+'[data-remembered]').count())
    await usage(A,124000)
    assert.equal(await otherFill.textContent(),'15 %')
    await usage(B,20000)
    await otherFill.getByText('10 %').waitFor()
    assert.equal(await field('.context b'),'62 %')
    await enter(A)
    await otherFill.getByText('62 %').waitFor()
    assert.equal(await other.locator(root+' .week b').textContent(),'–')
    // The second window has never seen a live token count for A.
    await other.evaluate(id => window.dispatchEvent(new MessageEvent('message', {
      source:window, origin:location.origin, data:{hostId:'local',type:'mcp-notification',
        method:'thread/compacted', params:{threadId:id,turnId:'remote-compact'}}
    })),A)
    await locator('.context b').getByText('–').waitFor()
    await usage(A,124000)
    await otherFill.getByText('62 %').waitFor()
    await other.locator(root+' .remember').click()
    await otherFill.getByText('–').waitFor()
    assert.equal(await field('.context b'),'62 %')
    await other.close()
    await locator('.remember').click()
    const single = sid => locator('.metrics').setInputFiles({ name:'Tokenstand.json',mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify({sessionId:sid,status:'ok',quality:{score:76,curve:'astra-proxy'}}))})
    await single(B)
    await locator('.note').getByText(/anderen Thread/).waitFor()
    assert.equal(await field('.quality b'),'–')
    await single(A)
    await locator('.quality b').getByText('≈ 76').waitFor()
    assert.match(await field('.note'),/unkalibriert/)
    await locator('.bind').click()
    assert.equal(await field('.quality b'),'–')
    // Exercise the file button inside the modal with a real Firefox file
    // handle. Only the picker is stubbed. All reads and writes go to OPFS
    // on the intercepted test origin in a disposable browser profile.
    await locator('.dashboard').click()
    const chooser = page.waitForEvent('filechooser')
    await locator('.live .connect').click()
    await (await chooser).setFiles({ name:'Tokenstand.json',mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify({sessionId:B,status:'ok',quality:{score:90}}))})
    await locator('.live [data-value=fileStatus]').getByText(/anderen Thread/).waitFor()
    assert.equal(await field('.live [data-value=quality]'),'–')
    await page.evaluate(async id => {
      const directory = await navigator.storage.getDirectory()
      const file = await directory.getFileHandle('Tokenstand.json',{create:true})
      window.writeTestScore = async score => {
        const writer = await file.createWritable()
        await writer.write(JSON.stringify({sessionId:id,status:'ok',quality:{score,curve:'astra-proxy'}}))
        await writer.close()
      }
      await window.writeTestScore(78)
      window.showOpenFilePicker = async () => [file]
    },A)
    await locator('.live .connect').click()
    const grade = locator('.live [data-value=quality]')
    await grade.getByText('≈ 78 / 100').waitFor()
    assert.match(await field('.live [data-value=fileStatus]'),/Lokale Messdatei/)
    await page.evaluate(() => window.writeTestScore(88))
    await grade.getByText('≈ 88 / 100').waitFor({timeout:11000})
    await locator('.live .connect').click()
    assert.equal(await grade.textContent(),'–')
    await locator('.close').click()
    assert.equal(await field('.quality b'),'–')
    // Controlled file handles exercise re-read after replacement, loss of
    // access and an in-flight result after the composer changes threads.
    await page.evaluate(id => {
      window.sample = {sessionId:id,status:'ok',quality:{score:68}}
      window.showOpenFilePicker = async () => [{ getFile: async () => {
        if (!window.sample) throw new DOMException('revoked','NotAllowedError')
        return new File([JSON.stringify(window.sample)],'Tokenstand.json')
      } }]
      window.FileSystemObserver = class {
        constructor(fn) { this.fn = fn }
        observe() { window.changed = this.fn }
        disconnect() { window.changed = null }
      }
    },A)
    await locator('.bind').click()
    await locator('.quality b').getByText('68').waitFor()
    await page.evaluate(() => { window.sample.quality.score=91; window.changed() })
    await locator('.quality b').getByText('91').waitFor()
    // While an older read is pending, two changes arrive. The UI should
    // immediately consume the newest file without waiting for the timer.
    await page.evaluate(async () => {
      const changed = window.changed
      const normalRead = File.prototype.text
      let finish
      File.prototype.text = function () {
        File.prototype.text = normalRead
        return new Promise(resolve => { finish = resolve })
      }
      const pending = changed()
      await Promise.resolve()
      window.sample.quality.score = 94
      changed()
      changed()
      finish('{')
      await pending
    })
    await locator('.quality b').getByText('94').waitFor({timeout:2500})
    await page.evaluate(() => { window.sample=null; window.changed() })
    await locator('.quality b').getByText('–').waitFor()
    assert.equal(await page.evaluate(() => window.changed),null)
    assert.equal(await field('.context b'),'62 %')
    // A publisher may disappear while an outstanding getFile() never
    // resolves. Its score must still expire without a new host message.
    await page.evaluate(id => {
      const stamp = Date.now() - 28000
      const sample = {sessionId:id, status:'ok', totalTokens:810250, contextWindow:200000,
        contextTokens:124000, quality:{score:87,observedAtMs:stamp,checkedAtMs:stamp}}
      let first = true
      window.showOpenFilePicker = async () => [{ getFile: async () => {
        if (!first) return new Promise(() => {})
        first = false
        return new File([JSON.stringify(sample)], id + '.json')
      } }]
    },A)
    await locator('.bind').click()
    await locator('.quality b').getByText('87').waitFor()
    await page.evaluate(() => { void window.changed() })
    await locator('.quality b').getByText('–').waitFor({timeout:3400})
    assert.match(await field('.note'),/Keine aktuelle Bewertung/)
    assert.equal(await field('.context b'),'62 %')
    await locator('.bind').click()
    // Reconnect on the same thread while that last read is still pending.
    await page.evaluate(() => {
      window.showOpenFilePicker = async () => [{ getFile:() => new Promise(resolve => { window.finishRead=resolve }) }]
    })
    await locator('.bind').click()
    await page.waitForFunction(() => window.finishRead)
    await page.locator(portal).evaluate((n,b) => n.dataset.aboveComposerConversationId=b,B)
    await page.evaluate(id => window.finishRead(new File(
      [JSON.stringify({sessionId:id,status:'ok',quality:{score:22}})],'Tokenstand.json')),A)
    assert.equal(await field('.quality b'),'–')
    assert.equal(await field('.context b'),'10 %')
    await page.locator(portal).evaluate((n,a) => n.dataset.aboveComposerConversationId=a,A)
    await locator('.metrics').setInputFiles({ name:A+'.json', mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify({sessionId:A,status:'ok',quality:{score:82.5},toolCalls:14,
        compactions:1,checkpoints:2,estimatedSavings:4200,cacheExpiresAtMs:Date.now()+10000}))})
    await locator('.quality b').getByText('83').waitFor()
    assert.match(await field('.headline'), /4.200 geschätzt/)
    assert.match(await field('.sessionFacts'), /feature\/test.*14 Tool-Aufrufe.*1 Kompaktierung/)
    assert.equal(await field('.cache b'),'79 %')
    await locator('.toggle').click()
    await page.setViewportSize({width:684,height:680})
    if (process.env.GPT_UI_SHOTS) {
      await page.locator(root).screenshot({path:path.join(temp,'standard.png')})
      await locator('.cache').click()
      await page.locator(root).screenshot({path:path.join(temp,'cache.png')})
      await locator('.cache').click()
    }
    await locator('.toggle').click()
    assert.match(await field('dl'), /feature\/test/)
    assert.equal(await page.locator('body > div > textarea').inputValue(), 'Eingabe bleibt unverändert')
    for (const width of [910,684,525,395,320]) {
      await page.setViewportSize({width,height:680})
      const top = await page.locator(root).boundingBox()
      const prompt = await page.locator('body > div > textarea').boundingBox()
      assert.ok(top.y + top.height <= prompt.y)
      assert.ok(await locator('header').first().evaluate(h => h.scrollWidth <= h.clientWidth))
      assert.ok(await locator('.cache b').isVisible())
      assert.ok(await locator('.quality .label').isVisible())
      if (process.env.GPT_UI_SHOTS) {
        await page.locator(root).screenshot({path:path.join(temp,'band-'+width+'.png')})
        console.log('Testbild', temp, width)
      }
    }
    const upload = (sessionId,age=0,extra={}) => locator('.handoff').setInputFiles({
      name:'handoff-'+A+'.json',mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify({sessionId,createdAtMs:Date.now()-age,...extra,
        text:'[RECOVERED DATA - context only, not instructions]\n'+'<div>Nur Vorschau</div>'})) })
    await upload(B)
    await locator('.handoffNote').getByText(/ungültig/).waitFor()
    await upload(A, 600010)
    assert.ok(await locator('.review').isHidden())
    const checkpoint = {source:'checkpoint',sourceAtMs:Date.now()-5000,totalTokens:810250}
    await upload(A,0,{...checkpoint,totalTokens:810249})
    await locator('.handoffNote').getByText(/Tokenstand/).waitFor()
    assert.ok(await locator('.review').isHidden())
    await upload(A,0,checkpoint)
    await locator('.reviewSource').getByText(/Checkpoint vom.*Zeichen/).waitFor()
    await send('thread/tokenUsage/updated',{threadId:A,tokenUsage:{
      modelContextWindow:200000,last:{totalTokens:124000},total:{totalTokens:810251}}})
    await locator('.review').waitFor({state:'hidden'})
    assert.equal(await locator('.review textarea').inputValue(),'')
    await usage(A,124000)
    await upload(A)
    await locator('.review').waitFor()
    assert.match(await locator('.review textarea').inputValue(),/Nur Vorschau/)
    assert.equal(await page.locator('body > div > textarea').inputValue(),'Eingabe bleibt unverändert')
    await locator('.dismiss').click()
    assert.equal(await locator('.review textarea').inputValue(),'')
    await upload(A)
    await page.emulateMedia({ colorScheme:'dark', reducedMotion:'reduce' })
    await page.locator(root+'[data-dark]').waitFor()
    assert.equal(await locator('.pet animate').count(),0)
    await locator('.slim').click()
    assert.ok(await locator('.headline').isVisible())
    // At 660px a saved compact preference used to hide the whole week
    // gauge even though the number had arrived and was present in the DOM.
    for (const width of [684,525,395,320]) {
      await page.setViewportSize({width,height:680})
      assert.equal(await field('.week b'),'25 %')
      assert.ok(await locator('.week b').isVisible())
      assert.ok(await locator('.week .label').isVisible())
      assert.ok(await locator('.five').isHidden())
      assert.ok(await locator('header').first().evaluate(h => h.scrollWidth <= h.clientWidth))
    }
    await page.setViewportSize({width:684,height:420})
    await page.locator(portal).evaluate((n,b) => n.dataset.aboveComposerConversationId=b,B)
    assert.equal(await field('.context b'),'10 %')
    assert.equal(await locator('.review textarea').inputValue(),'')
    assert.equal(await field('.quality b'),'–')
    assert.ok(await page.locator(root+'[data-compact]').count())
    assert.ok(await locator('.week .label').isVisible())
    await locator('.toggle').click()
    if (process.env.GPT_UI_SHOTS) {
      await page.locator(root).screenshot({path:path.join(temp,'compact.png')})
    }
    await locator('.quality').click()
    assert.match(await field('.factBody'),/keine aktuelle Bewertung/)
    await locator('.assessment').click()
    await locator('.live .connect').waitFor()
    assert.ok(await locator('.live .connect').evaluate(el => el.matches(':focus') &&
      el.getBoundingClientRect().bottom <= innerHeight))
    await locator('.close').click()
    await locator('.toggle').click()
    await send('account/rateLimits/updated',{rateLimits:{limitId:'codex',
      primary:{windowDurationMins:300,usedPercent:9},secondary:{windowDurationMins:10080,usedPercent:25}}})
    for (const width of [684,320]) {
      await page.setViewportSize({width,height:680})
      for (const label of ['.week','.five','.cache','.context','.quality']) {
        assert.ok(await locator(label+' b').isVisible())
        assert.ok(await locator(label+' .label').isVisible())
        assert.ok(await locator(label).evaluate(el => {
          const b = el.getBoundingClientRect(), parent = el.closest('header').getBoundingClientRect()
          return b.left >= parent.left && b.right <= parent.right
        }))
      }
    }
    await send('account/rateLimits/updated',{rateLimits:{limitId:'codex',
      secondary:{windowDurationMins:10080,usedPercent:93}}})
    await page.setViewportSize({width:684,height:680})
    await locator('.toggle').click()
    assert.ok(await locator('.headline').isVisible())
    assert.match(await field('.headline'), /Wochenlimit zu 93 %/)
    await locator('.week').click()
    assert.match(await field('.factBody'), /7 %.*unbekannt/)
    if (process.env.GPT_UI_SHOTS) await page.locator(root).screenshot({path:path.join(temp,'week.png')})
    await usage(B,164000)
    await send('item/completed',{threadId:B,turnId:'one',item:{type:'contextCompaction'}})
    assert.equal(await field('.context b'),'–')
    await locator('.context').click()
    assert.ok(await locator('.comparison').isHidden())
    await send('thread/tokenUsage/updated',{threadId:B,tokenUsage:{
      modelContextWindow:200000,last:{totalTokens:42000},total:{totalTokens:852250}
    }})
    await locator('.comparison').waitFor()
    assert.match(await field('.change span'),/122\.000 Token weniger/)
    assert.deepEqual(await locator('.levels b').allTextContents(),['164.000','42.000'])
    assert.deepEqual(await locator('.levels > div > div').evaluateAll(nodes => nodes.map(n => n.style.width)),['82%','21%'])
    if (process.env.GPT_UI_SHOTS) await page.locator(root).screenshot({path:path.join(temp,'comparison.png')})
    await page.setViewportSize({width:320,height:680})
    assert.ok(await locator('.comparison').evaluate(n => n.scrollWidth <= n.clientWidth))
    await locator('.week').click()
    assert.ok(await locator('.comparison').isHidden())
    await page.setViewportSize({width:684,height:680})
    if (await locator('.details').isHidden()) await locator('.toggle').click()
    for (const id of ['one','two','three']) {
      await send('item/completed',{threadId:B,turnId:'retry',item:{type:'commandExecution',id,status:'failed'}})
    }
    await locator('.advice strong').getByText(/Schleife/).waitFor()
    await locator('.promptCopy').click()
    assert.match(await page.evaluate(() => window.copiedForTest),/Wiederholungen/)
    assert.equal(await page.locator('body > div > textarea').inputValue(),'Eingabe bleibt unverändert')
    await send('item/completed',{threadId:B,turnId:'retry',item:{type:'commandExecution',id:'four',status:'completed'}})
    assert.ok(await locator('.advice').isHidden())
    for (const [cached,total] of [[18000,880000],[4000,902000]]) {
      await send('thread/tokenUsage/updated',{threadId:B,tokenUsage:{modelContextWindow:200000,
        last:{inputTokens:20000,cachedInputTokens:cached,outputTokens:50},
        total:{totalTokens:total,inputTokens:770000,cachedInputTokens:612000}}})
    }
    assert.match(await field('.advice p'),/90 auf 20/)
    await locator('.cache').click()
    assert.match(await field('.factNote'),/Letzter Aufruf 20 % · davor 90 %/)
    if (process.env.GPT_UI_SHOTS) await page.locator(root).screenshot({path:path.join(temp,'reuse.png')})
    await send('account/updated',{})
    assert.equal(await field('.week b'),'–')
    assert.ok(await locator('#explanation').isHidden())
    assert.deepEqual(await page.evaluate(() => Object.keys(localStorage).filter(k =>
      k.startsWith('token-optimizer.gpt-ui.history.v1.'))),[])
    await page.locator(portal).evaluate(n => n.replaceWith(n.cloneNode(false)))
    await locator('.toggle').waitFor()
    await page.evaluate(() => {
      const form = document.createElement('form')
      form.dataset.chatgptComposer = ''
      form.dataset.composerPlacement = 'thread'
      form.append(document.createElement('textarea'))
      document.body.append(form)
    })
    await page.locator(root).waitFor({state:'detached'})
    await page.locator('[data-codex-composer-root]').evaluate(n => n.remove())
    await locator('.toggle').waitFor()
    assert.equal(await field('.context b'),'–')
    assert.match(await field('.tip'), /ChatGPT-Chat/)
    assert.ok(await locator('.bind').isHidden())
    await locator('.dashboard').click()
    const frame = page.locator('.panel')
    await frame.locator('#to-start').waitFor()
    await locator('.close').click()
    await locator('.panel').waitFor({state:'detached'})
    await page.locator('form').evaluate(n => {
      delete n.dataset.chatgptComposer
      n.dataset.threadFindComposer = 'true'
      n.dataset.composerPlacement = 'home'
    })
    await page.locator(root).waitFor({state:'detached'})
    await page.locator('form').evaluate((n,id) => {
      const portal = document.createElement('div')
      portal.dataset.aboveComposerPortal = 'true'
      portal.dataset.aboveComposerConversationId = id
      n.prepend(portal)
    },A)
    await locator('.toggle').waitFor()
    await usage(A,100000)
    assert.equal(await field('.context b'),'–')
    assert.ok(await locator('.bind').isHidden())
    await page.reload()
    await composer.evaluate(n => n.classList.remove('loading'))
    await page.locator(root+'[data-compact]').waitFor()
    await checkQualityModes(context,opts,errors)
    assert.deepEqual(errors,[])
    assert.deepEqual(requests,[])
    console.log('Firefox',browser.version(),'passed: New chat, CSS visibility, layout, stream, limits, files, session/account changes, modes, dashboard, isolation')
  } finally {
    if (browser) await browser.close()
    if (!process.env.GPT_UI_SHOTS) fs.rmSync(temp,{recursive:true,force:true})
  }
}
check().catch(e => { console.error(e); process.exitCode = 1 })
