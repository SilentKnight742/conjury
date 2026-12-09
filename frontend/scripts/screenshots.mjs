// G3.5a screenshots (not part of CI). Every screen shows real data: the
// scripted lumen run (backend/scripts/demo_lumen.py) composing each space
// from the blocks in docs/design/blocks.md through Conjury's real MCP
// tools. It is a script, not a real agent. Each shot is named after the
// design screen it reproduces (docs/design/screens.md).
//
//   cd backend && uv run python scripts/demo_lumen.py --db /tmp/demo.db \
//     --stages root,area,empty,contribute,wrapper,no_agent > /tmp/spaces.json
//   CONJURY_DB=/tmp/demo.db CONJURY_AGENT_PRESENCE_S=86400 make dev-backend   # and: npm run dev
//   node scripts/screenshots.mjs --spaces /tmp/spaces.json --out ../docs/screenshots/g35a
//
// CONJURY_AGENT_PRESENCE_S keeps the scripted agent "connected" while the
// shots are taken. Set CHROMIUM_PATH to use a system Chromium.
import { chromium } from '@playwright/test'
import { mkdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { parseArgs } from 'node:util'

const { values: a } = parseArgs({
  options: {
    base: { type: 'string', default: 'http://localhost:5173' },
    out: { type: 'string', default: '../docs/screenshots/g35a' },
    spaces: { type: 'string' },
    only: { type: 'string' },
  },
})
const run = JSON.parse(readFileSync(a.spaces, 'utf8').trim().split('\n').pop())
const S = run.spaces
mkdirSync(a.out, { recursive: true })

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined })
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })
await ctx.addInitScript((visitor) => {
  if (!sessionStorage.getItem('shots')) {
    localStorage.clear()
    sessionStorage.setItem('shots', '1')
  }
  localStorage.setItem('conjury.visitor', visitor)
}, run.visitor)
const page = await ctx.newPage()

const want = (name) => !a.only || a.only.split(',').some((o) => name.includes(o))
const shot = async (name) => {
  await page.waitForTimeout(700) // let swaps, measurements and the stream settle
  const file = join(a.out, `${name}.png`)
  await page.screenshot({ path: file })
  console.log(file)
}
const go = async (path) => {
  await page.goto(a.base + path)
  await page.waitForSelector('.cj-landing')
  await page.waitForTimeout(500)
}
const ids = async (space, node = space) => {
  const res = await page.evaluate(
    async ([n, v]) => (await fetch(`/api/nodes/${n}/layer`, { headers: { 'X-Conjury-Visitor': v } })).json(),
    [node, run.visitor],
  )
  return Object.fromEntries(res.children.map((c) => [c.title, c.id]))
}
const at = (space, node, q = '') => `/spaces/${space}${node && node !== space ? `/at/${node}` : ''}${q}`

await page.goto(a.base + '/')
const areas = await ids(S.area)
const py = areas['Python bindings']
const goBind = areas['Go bindings']
const emptyPy = (await ids(S.empty))['Python bindings']
const examples = (await ids(S.empty, emptyPy)).Examples
const noAgentPy = (await ids(S.no_agent))['Python bindings']

const shots = [
  ['36-nav-N1Root', at(S.area, S.area)],
  ['37-nav-N1RootFar', at(S.area, S.area, '?cam=far')],
  ['38-nav-N2Py', at(S.area, py)],
  ['39-nav-N2PyMid', at(S.area, py, '?cam=mid')],
  ['40-nav-N2PyFar', at(S.area, py, '?cam=far')],
  ['41-nav-N3MmWhole', at(S.area, py, '?cam=mid'), 1],
  ['42-nav-N3MmHalf', at(S.area, py, '?cam=mid'), 2],
  ['43-nav-N3MmNear', at(S.area, py, '?cam=mid'), 3.5],
  ['44-nav-N4MapCanvas', at(S.area, py, '?map=canvas')],
  ['45-nav-N5MapMap', at(S.area, py, '?map=map')],
  ['46-nav-N5RootMap', at(S.area, S.area, '?map=map')],
  ['30-task-S1NoAgent', at(S.no_agent, noAgentPy)],
  ['33-task-S4Empty', at(S.empty, examples)],
  ['34-task-S5Fog', at(S.area, goBind)],
]
for (const [name, path, mm] of shots) {
  if (!want(name)) continue
  await go(path)
  if (mm && mm > 1) {
    // The minimap's own zoom: scroll over its middle.
    const box = await page.locator('.cj-minimap-svg').boundingBox()
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
    const steps = Math.round(Math.log(mm) / 0.2)
    for (let i = 0; i < steps; i++) await page.mouse.wheel(0, -100)
  }
  await shot(name)
}

await browser.close()
