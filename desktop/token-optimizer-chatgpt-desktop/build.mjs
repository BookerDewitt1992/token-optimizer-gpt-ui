// Bundle only pure upstream helpers. No node_modules, network or runtime transpilation.
import { readFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'

function read(file) { return readFileSync(new URL(file, import.meta.url), 'utf8') }
const common = ['clawd', 'format', 'pose'].map(name =>
  stripTypeScriptTypes(read('../token-optimizer-desktop/src/' + name + '.ts')))
const historyModule = read('history.mjs').replace("import { isId } from './events.mjs'", '')
const eventsModule = read('events.mjs').replace("import { initialPose, reducePose } from '../token-optimizer-desktop/src/pose.ts'", '')
const source = [...common, eventsModule, historyModule, read('insights.mjs'), read('live.mjs'),
  read('quality-feed.mjs'), read('band.mjs')].join('\n')
  .replace(/^export /gm, '')
  .replace('/* BAND_CSS */ ""', () => JSON.stringify(read('band.css')))
process.stdout.write("(() => {\n'use strict'\n" + source + "\n})()\n")
