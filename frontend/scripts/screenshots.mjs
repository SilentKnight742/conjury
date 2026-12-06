// G3 screenshots (not part of CI). Every screen shows real data: the scripted
// lumen run (backend/scripts/demo_lumen.py) played through Conjury's real MCP
// tools. It is a script, not a real agent.
//
//   cd backend && uv run python scripts/demo_lumen.py --db /tmp/demo.db \
//     --stages brief,connected,questions,answered,outline,approved,building,pick,done,no_agent,disconnected \
//     > /tmp/spaces.json
//   CONJURY_DB=/tmp/demo.db CONJURY_AGENT_PRESENCE_S=86400 make dev-backend   # and: npm run dev
//   node scripts/screenshots.mjs --spaces /tmp/spaces.json --out ../docs/screenshots/g3
//
// CONJURY_AGENT_PRESENCE_S keeps the scripted agent "connected" while the
// shots are taken. Set CHROMIUM_PATH to use a system Chromium. Connection
// tokens are masked before any shot.
import { chromium } from '@playwright/test'
import { mkdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { parseArgs } from 'node:util'

const { values: a } = parseArgs({
  options: {
    base: { type: 'string', default: 'http://localhost:5173' },
    out: { type: 'string', default: '../docs/screenshots/g3' },
    spaces: { type: 'string' },
    only: { type: 'string' },
  },
})
const run = JSON.parse(readFileSync(a.spaces, 'utf8'))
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

const maskTokens = () =>
  page.evaluate(() => {
    for (const el of document.querySelectorAll('.copy-field'))
      el.textContent = el.textContent.replace(/cj_[A-Za-z0-9_-]+/g, 'cj_••••••••••••')
  })
const shot = async (name) => {
  if (a.only && !a.only.split(',').includes(name)) return
  await page.waitForTimeout(900) // let transitions and the stream settle
  await maskTokens()
  const file = join(a.out, `${name}.png`)
  await page.screenshot({ path: file })
  console.log(file)
}
const go = async (path) => {
  await page.goto(a.base + path)
  await page.waitForSelector('.topbar')
  await page.waitForTimeout(600)
}
const card = (title) => page.locator('.node-card', { hasText: title }).locator('.compact')
const nodeId = async (space, title) => {
  const res = await page.evaluate(
    async ([s, v]) => (await fetch(`/api/nodes/${s}/canvas`, { headers: { 'X-Conjury-Visitor': v } })).json(),
    [space, run.visitor],
  )
  return res.children.find((c) => c.title === title).id
}

// 01 new space
await go('/new')
await page.locator('textarea').fill(
  'I want to make my first contribution to lumen. I know Python well and a bit of Rust. Find me something I can finish in a weekend, ideally in the Python bindings or the docs, and help me understand the code around it.',
)
await page.locator('.field input').fill('github.com/lumen-db/lumen')
await shot('01-new-space')
await go(`/spaces/${S.brief}`)
await page.getByRole('button', { name: 'New connection' }).click()
await page.waitForSelector('.copy-field')
await shot('01-connect-token')
await go(`/spaces/${S.connected}`)
await shot('01-new-space-connected')

// 02 questions
await go(`/spaces/${S.questions}`)
await page.getByRole('radio', { name: 'Yes' }).click()
await shot('02-questions')
await go(`/spaces/${S.answered}`)
await shot('02-questions-answered')

// 03 outline
await go(`/spaces/${S.outline}`)
await shot('03-outline')
const row = (title) => page.locator('.outline-row').filter({ has: page.locator('.outline-title', { hasText: new RegExp(`^${title}`) }) })
await row('Candidate issues').getByRole('button', { name: 'Remove' }).click()
await row('Python bindings').getByRole('button', { name: 'Add a note' }).click()
await page.getByLabel('Note on Python bindings').fill('Also point me to the docs pages about cursors')
await page.getByLabel('Note on Python bindings').press('Enter')
await shot('03-outline-edited')
await go(`/spaces/${S.approved}`)
await shot('03-outline-approved')

// 04 live build
await go(`/spaces/${S.building}`)
await shot('04-build-early')
await go(`/spaces/${S.pick}`)
await shot('04-build-pick')
await go(`/spaces/${S.done}`)
await page.getByRole('button', { name: /Open Activity/ }).click()
await shot('04-build-done')
await page.getByRole('button', { name: 'Minimise Activity' }).click()

// 05 root, 06 preview
await go(`/spaces/${S.done}`)
await shot('05-root')
await card('My issue').click()
await shot('06-preview')
await page.keyboard.press('Escape')
await page.waitForTimeout(500)
await card('Getting started').click()
await shot('06-preview-getting-started')
await go(`/spaces/${S.no_agent}`)
await card('My issue').click()
await shot('06-preview-no-agent')

// 07 inside My issue, and a record window
const mine = await nodeId(S.done, 'My issue')
await go(`/spaces/${S.done}/nodes/${mine}`)
await page.waitForSelector('.widget')
await shot('07-inside-my-issue')
await page.locator('.row', { hasText: 'bindings/python/src/cursor.rs' }).click()
await page.waitForSelector('.excerpt')
await shot('07-record-cursor-rs')

// 08 working on it: plan ticks by you and Claude Code, and Activity in My issue
const working = await nodeId(S.working, 'My issue')
await go(`/spaces/${S.working}/nodes/${working}`)
await page.getByRole('button', { name: /Open Activity/ }).click()
await shot('08-working')

// 09 asking for more: an outline addition in the root chat
await go(`/spaces/${S.more}`)
await shot('09-ask-for-more')
await go(`/spaces/${S.more_approved}`)
await page.getByRole('button', { name: 'Open Chat' }).click()
await shot('09-ask-for-more-approved')

// 10 developer screens and states
await go(`/spaces/${S.working}/dev/gaps`)
await shot('10a-gaps')
await page.locator('.dev-table tbody tr').nth(2).click()
await shot('10a-gaps-open')
await go(`/spaces/${S.refused}/dev/events`)
await shot('10b-events')
await page.getByLabel('Only refused').check()
await page.locator('.dev-table tbody tr.is-refused').first().click()
await shot('10b-events-open')
await go(`/spaces/${S.no_agent}`)
await shot('10c-no-agent')
await go(`/spaces/${S.disconnected}`)
await shot('10d-disconnected')
await go(`/spaces/${S.refused}`)
await shot('10e-write-refused')
const empty = await nodeId(S.more_approved, 'Node bindings')
await go(`/spaces/${S.more_approved}/nodes/${empty}`)
await shot('10f-empty-node')

// Undesigned screens (docs/design/undesigned.md)
await go('/')
await shot('u-home')
await go(`/spaces/${S.working}`)
await shot('u-delete-request')
const cand = await nodeId(S.working, 'Candidate issues')
await go(`/spaces/${S.working}/nodes/${cand}`)
await shot('u-table-view')

await browser.close()
