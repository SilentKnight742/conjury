// The live-build GIF (not part of CI). It starts the scripted lumen run
// (backend/scripts/demo_lumen.py, which plays the case through Conjury's
// real MCP tools; it is a script, not a real agent), opens the new space,
// and records the screen while the run builds it.
//
//   node scripts/record-demo.mjs --db /tmp/demo.db --out ../docs/demo
//   python3 scripts/frames-to-gif.py ../docs/demo/frames ../docs/demo/g3-live-build.gif --speed 2
//
// The backend must be serving the same database (CONJURY_DB) with the Vite
// dev server running. Set CHROMIUM_PATH to use a system Chromium.
import { chromium } from '@playwright/test'
import { spawn } from 'node:child_process'
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import { parseArgs } from 'node:util'

const { values: a } = parseArgs({
  options: {
    base: { type: 'string', default: 'http://localhost:5173' },
    out: { type: 'string', default: '../docs/demo' },
    db: { type: 'string' },
    pace: { type: 'string', default: '0.45' },
  },
})
const VISITOR = 'lumen-demo-visitor-000001'
const size = { width: 1440, height: 900 }
const frames = join(a.out, 'frames')
rmSync(frames, { recursive: true, force: true })
mkdirSync(frames, { recursive: true })

const run = spawn(
  'uv',
  ['--directory', '../backend', 'run', 'python', 'scripts/demo_lumen.py', '--db', a.db, '--stages', 'done', '--pace', a.pace, '--start-delay', '3'],
  { stdio: ['ignore', 'pipe', 'inherit'] },
)
const lines = createInterface({ input: run.stdout })
const space = await new Promise((resolve) => lines.once('line', (l) => resolve(JSON.parse(l).space)))
const finished = new Promise((resolve) => run.on('exit', resolve))

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined })
const ctx = await browser.newContext({ viewport: size })
await ctx.addInitScript((v) => localStorage.setItem('conjury.visitor', v), VISITOR)
const page = await ctx.newPage()
await page.goto(`${a.base}/spaces/${space}`)
await page.waitForSelector('.topbar')

const times = []
const cdp = await ctx.newCDPSession(page)
cdp.on('Page.screencastFrame', async ({ data, metadata, sessionId }) => {
  writeFileSync(join(frames, `${String(times.length).padStart(5, '0')}.png`), Buffer.from(data, 'base64'))
  times.push(metadata.timestamp)
  await cdp.send('Page.screencastFrameAck', { sessionId }).catch(() => {})
})
await cdp.send('Page.startScreencast', { format: 'png', maxWidth: size.width, maxHeight: size.height })

await finished
await page.waitForTimeout(2500)
// End on the in-place preview of the node that needs you.
await page.getByRole('button', { name: 'Minimise Activity' }).click().catch(() => {})
await page.waitForTimeout(600)
await page.locator('.node-card', { hasText: 'My issue' }).locator('.compact').click()
await page.waitForTimeout(2500)

await cdp.send('Page.stopScreencast')
writeFileSync(join(frames, 'times.json'), JSON.stringify(times))
await ctx.close()
await browser.close()
console.log(frames, `${times.length} frames`)
