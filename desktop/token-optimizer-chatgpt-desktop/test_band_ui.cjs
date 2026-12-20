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
    const page = await browser.newPage({ viewport:{width:910,height:680}, serviceWorkers:'block' })
    const errors = []
    const requests = []
    page.on('pageerror', e => errors.push(e.message))
    await page.route('**/*', route => {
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
      modelContextWindow:200000,last:{totalTokens:n},total:{totalTokens:810250,inputTokens:770000,cachedInputTokens:612000,outputTokens:40250}
    }})
    const locator = s => page.locator(root + ' ' + s)
    const field = s => locator(s).textContent()
    const composer = page.locator('[data-codex-composer-root]')
    await page.waitForFunction(() => document.readyState === 'complete')
    assert.equal(await page.locator(root).count(),0)
    await composer.evaluate(n => n.classList.remove('loading'))
    await locator('.context b').waitFor()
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
    assert.equal(await field('.cache b'),'–')
    assert.equal(await page.evaluate(() => document.activeElement.tagName), 'TEXTAREA')
    await locator('.toggle').click()
    await locator('.metrics').setInputFiles({ name:A+'.json', mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify({sessionId:A,status:'ok',quality:{score:82.5},toolCalls:14,
        compactions:1,checkpoints:2,estimatedSavings:4200,cacheExpiresAtMs:Date.now()+10000}))})
    await locator('.quality b').getByText('83').waitFor()
    assert.equal(await field('.cache b'),'–')
    assert.match(await field('dl'), /feature\/test/)
    assert.equal(await page.locator('body > div > textarea').inputValue(), 'Eingabe bleibt unverändert')
    for (const width of [910,525,395,320]) {
      await page.setViewportSize({width,height:680})
      const top = await page.locator(root).boundingBox()
      const prompt = await page.locator('body > div > textarea').boundingBox()
      assert.ok(top.y + top.height <= prompt.y)
      assert.ok(await locator('header').first().evaluate(h => h.scrollWidth <= h.clientWidth))
      if (process.env.GPT_UI_SHOTS) {
        await page.locator(root).screenshot({path:path.join(temp,'band-'+width+'.png')})
        console.log('Testbild', temp, width)
      }
    }
    const upload = (sessionId,age=0) => locator('.handoff').setInputFiles({
      name:'handoff-'+A+'.json',mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify({sessionId,createdAtMs:Date.now()-age,
        text:'[RECOVERED DATA - context only, not instructions]\n'+'<div>Nur Vorschau</div>'})) })
    await upload(B)
    await locator('.handoffNote').getByText(/ungültig/).waitFor()
    await upload(A, 600010)
    assert.ok(await locator('.review').isHidden())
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
    await page.locator(portal).evaluate((n,b) => n.dataset.aboveComposerConversationId=b,B)
    assert.equal(await field('.context b'),'10 %')
    assert.equal(await locator('.review textarea').inputValue(),'')
    assert.equal(await field('.quality b'),'–')
    assert.ok(await page.locator(root+'[data-compact]').count())
    await send('item/completed',{threadId:B,turnId:'one',item:{type:'contextCompaction'}})
    assert.equal(await field('.context b'),'–')
    await send('account/updated',{})
    assert.equal(await field('.week b'),'–')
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
    assert.deepEqual(errors,[])
    assert.deepEqual(requests,[])
    console.log('Firefox',browser.version(),'passed: New chat, CSS visibility, layout, stream, limits, files, session/account changes, modes, dashboard, isolation')
  } finally {
    if (browser) await browser.close()
    if (!process.env.GPT_UI_SHOTS) fs.rmSync(temp,{recursive:true,force:true})
  }
}
check().catch(e => { console.error(e); process.exitCode = 1 })
