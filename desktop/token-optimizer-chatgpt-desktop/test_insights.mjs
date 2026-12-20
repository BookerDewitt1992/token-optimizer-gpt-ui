import test from 'node:test'
import assert from 'node:assert/strict'
import { bandHeadline, sessionSavings, quotaInfo, optimizationAdvice } from './insights.mjs'

test('Local recommendations prioritize failed retries, context pressure, then measured reuse', () => {
  const s = {lastReuse:42,previousReuse:72}
  assert.equal(optimizationAdvice({}),null)
  assert.equal(optimizationAdvice({...s,previousReuse:71}),null)
  assert.match(optimizationAdvice(s).body,/72 auf 42/)
  assert.match(optimizationAdvice({...s,contextPercent:85}).title,/Kontext/)
  assert.match(optimizationAdvice({...s,quality:{score:68},failedAttempts:3}).title,/Schleife/)
  assert.equal(headline({failedAttempts:3}).tone,'warn')
  assert.equal(headline({failedAttempts:3},{week:{percentUsed:100}}).title,'Wochenlimit erreicht')
})

const headline = (s, rest = {}) => bandHeadline(s, {id:'active', ...rest})
test('Savings do not mix measurements, estimates and cached input', () => {
  assert.equal(sessionSavings({cachedInputTokens:8000, estimatedSavings:null}), '')
  assert.equal(sessionSavings({measuredSavings:0,estimatedSavings:4200}), '0 gemessen · 4.200 geschätzt')
  assert.equal(sessionSavings({measuredSavings:-1,estimatedSavings:NaN}), '')
  assert.equal(headline({totalTokens:15780,cachedInputTokens:11008}).title, '15.780 Token gesamt')
  assert.equal(headline({estimatedSavings:400}).detail, '400 geschätzt')
})
test('Only the most urgent issue is shown above the gauges', () => {
  const s = {contextPercent:95,measuredSavings:10}
  const week = {percentUsed:100}, five = {percentUsed:93}
  assert.equal(headline(s,{week,five}).title,'Wochenlimit erreicht')
  assert.match(headline(s,{five}).title,/5-Stunden-Limit/)
  assert.match(headline(s,{score:53}).title,/Kontext fast voll/)
  assert.equal(headline({},{score:69}).tone,'warn')
  assert.equal(headline({},{score:70}).tone,'normal')
  assert.equal(headline({},{week:{percentUsed:90}}).tone,'bad')
  assert.match(headline({waitingOn:'approval'},{week}).title,/Freigabe/)
  assert.match(headline({waitingOn:'input'}).title,/Eingabe/)
  assert.match(headline({pose:'compact'}).title,/zusammen/)
  assert.match(headline(s,{chat:true,week}).detail,/Keine lokalen/)
  assert.match(headline({},{home:true,week}).title,/Wochenlimit/)
})
test('Account cards express remaining time only for a known reset', () => {
  const now = 12345678
  assert.match(quotaInfo(null,now),/keinen gültigen/)
  assert.match(quotaInfo({percentUsed:102},now),/^0 %.*unbekannt/)
  assert.match(quotaInfo({percentUsed:99.5,resetsAtMs:now+30100},now,'heute'),/^Unter 1 %.*heute.*1 Min/)
  assert.match(quotaInfo({percentUsed:25,resetsAtMs:now+90000000},now,'morgen'),/^75 %.*1 Tg. 1 Std./)
})
