// G3.5a screenshots (not part of CI). Every screen shows real data: the
// scripted lumen run (backend/scripts/demo_lumen.py) composing each space
// from the blocks in docs/design/blocks.md through Conjury's real MCP
// tools. It is a script, not a real agent. Each shot is named after the
// design screen it reproduces (docs/design/screens.md).
//
//   cd backend && uv run python scripts/demo_lumen.py --db /tmp/demo.db \
//     --stages root,area,empty,contribute,placed,explain,wrapper,no_agent > /tmp/spaces.json
//   CONJURY_DB=/tmp/demo.db CONJURY_AGENT_PRESENCE_S=86400 make dev-backend   # and: npm run dev
//   node scripts/screenshots.mjs --spaces /tmp/spaces.json --db /tmp/demo.db --out ../docs/screenshots/g35a
//
// The live-line shots (C3*) play the "working" stage into the same database
// while the page watches (--db; skip them with --only).
//
// CONJURY_AGENT_PRESENCE_S keeps the scripted agent "connected" while the
// shots are taken. Set CHROMIUM_PATH to use a system Chromium.
import { chromium } from '@playwright/test'
import { spawn } from 'node:child_process'
import { mkdirSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'

const { values: a } = parseArgs({
  options: {
    base: { type: 'string', default: 'http://localhost:5173' },
    out: { type: 'string', default: '../docs/screenshots/g35a' },
    spaces: { type: 'string' },
    db: { type: 'string' },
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
const widgets = async (node) =>
  page.evaluate(
    async ([n, v]) => (await fetch(`/api/nodes/${n}/layer/widgets`, { headers: { 'X-Conjury-Visitor': v } })).json(),
    [node, run.visitor],
  )
const wid = async (node, title) => (await widgets(node)).right.find((w) => w.title === title).id
const placedPy = (await ids(S.placed))['Python bindings']
const explainPy = (await ids(S.explain))['Python bindings']
const contribPy = (await ids(S.contribute))['Python bindings']
const issuesC = await wid(S.contribute, 'Issues')
const issuesP = await wid(S.placed, 'Issues')
const ciP = await wid(S.placed, 'CI')
const explainer = await wid(explainPy, 'Explainer')
const prs = await wid(explainPy, 'Open PRs on cursor.rs')
void placedPy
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
// Checkpoint 2: widgets, the thread, writing (each with what to do first).
const click = (sel) => async () => page.locator(sel).first().click()
const shots2 = [
  ['01-widgets-W1Issues', at(S.contribute, S.contribute, `?widget=${issuesC}`), click('.cj-chips .cj-chip:nth-child(2)')],
  ['02-widgets-W1Placed', at(S.placed, S.placed, `?widget=${issuesP}`), click('.cj-flyout-foot .cj-btn')],
  ['03-widgets-W2CI', at(S.placed, S.placed, `?widget=${ciP}`), click('.cj-flyout-foot .cj-btn')],
  ['09-widgets-W4Explain', at(S.explain, explainPy, `?widget=${explainer}`)],
  ['04-widgets-W5Reply', at(S.explain, explainPy, '?thread=1'), async () => page.locator('.cj-thread .cj-msgcard').nth(1).scrollIntoViewIfNeeded()],
  ['05-widgets-W5Output', at(S.explain, explainPy, `?widget=${prs}`)],
  ['06-widgets-W5Nope', at(S.explain, explainPy, '?thread=1')],
  ['10-widgets-W6Remove', at(S.placed, S.placed, `?widget=${issuesP}`), async () => {
    await page.getByRole('button', { name: 'More' }).click()
    await page.getByRole('menuitem', { name: 'Remove widget' }).click()
  }],
  ['12-chat-C1Idle', at(S.area, py)],
  ['13-chat-C2Thread', at(S.area, py, '?thread=1'), async () => page.locator('.cj-marker').nth(1).hover()],
  // The peek: the explain stage has the issues and PRs, so cursor.rs has chips.
  ['14-chat-C2PeekLeft', at(S.explain, explainPy, '?thread=1&peek=2')],
  ['15-chat-C2PeekRight', at(S.explain, explainPy, '?thread=1&peek=1')],
  ['15b-chat-C2PeekChip', at(S.explain, explainPy, '?thread=1&peek=2'), async () => {
    await page.locator('.cj-relchip').first().hover()
    await page.waitForTimeout(300)
  }],
  ['15c-chat-C2PeekRelated', at(S.explain, explainPy, '?thread=1&peek=2'), click('.cj-relchip')],
  ['15d-chat-C2Peek-1280', at(S.explain, explainPy, '?thread=1&peek=2'), async () => {
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.waitForTimeout(600)
  }],
  ['21-chat-C4Writing', at(S.area, py), async () => {
    await page.locator('.cj-dock-input').click()
    await page.locator('.cj-obj[data-block="file"]').first().click()
    await page.locator('.cj-dock-input').click()
    await page.keyboard.type('why does fetchmany ignore size? see @cur')
  }],
  ['20-chat-TFlow-step01', at(S.contribute, S.contribute, '?thread=1')],
  ['20-chat-TFlow-step02', at(S.contribute, contribPy, '?thread=1')],
]
for (const [name, path, before] of shots2) {
  if (!want(name)) continue
  await go(path)
  if (before) await before()
  await shot(name)
  await page.setViewportSize({ width: 1440, height: 900 })
}

// The live line: play "working" into the database while the page watches.
if (a.db && ['C3', 'S6'].some((x) => want(x))) {
  const backend = resolve('..', 'backend')
  const demo = spawn('uv', ['run', 'python', 'scripts/demo_lumen.py', '--db', a.db, '--stages', 'working', '--pace', '1.4', '--start-delay', '6'], {
    cwd: backend,
    stdio: ['ignore', 'pipe', 'inherit'],
  })
  const first = await new Promise((ok) => demo.stdout.once('data', (d) => ok(JSON.parse(String(d).split('\n')[0]))))
  await go(at(first.space, first.node))
  await page.waitForSelector('.cj-liveline', { timeout: 30000 })
  await page.waitForTimeout(900)
  if (want('C3Working')) await shot('16-chat-C3Working')
  const before = await page.locator('.cj-world').getAttribute('style')
  await page.getByRole('button', { name: 'Follow' }).click()
  // Following holds the camera on the next change: wait until it has moved there.
  await page
    .waitForFunction((b) => document.querySelector('.cj-world')?.getAttribute('style') !== b, before, { timeout: 15000 })
    .catch(() => undefined)
  await page.waitForTimeout(900)
  if (want('C3Follow')) await shot('17-chat-C3Follow')
  await page.waitForSelector('.cj-countdown', { timeout: 40000 })
  await page.waitForTimeout(500)
  if (want('C3FollowTo')) await shot('18-chat-C3FollowTo')
  await page.waitForURL(/at\//, { timeout: 10000 }).catch(() => undefined)
  await page.waitForTimeout(1500)
  await page.mouse.move(700, 500)
  await page.mouse.wheel(0, 120)
  await page.waitForTimeout(600)
  if (want('C3FollowPaused')) await shot('19-chat-C3FollowPaused')
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.waitForTimeout(800)
  if (want('S6Narrow')) await shot('35-task-S6Narrow')
  await page.setViewportSize({ width: 1440, height: 900 })
  demo.kill()
}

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
