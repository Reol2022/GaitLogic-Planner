const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const { randomUUID } = require('node:crypto')

const base = 'https://127.0.0.1:18731'
const folder = 'evidence'
fs.mkdirSync(folder, { recursive: true })

async function main() {
  const browser = await chromium.launch({ channel: 'chrome' })
  const issues = []
  try {
    const ctx = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1440, height: 920 } })
    const p = await ctx.newPage()
    p.setDefaultTimeout(10000)
    p.on('pageerror', (e) => issues.push(['JS', p.url(), e.message.slice(0, 140)]))

    const creds = { username: 'va' + randomUUID().slice(0, 8), password: randomUUID(), nickname: '林跑者' }
    let token = ''
    async function api(method, path, data) {
      const r = await ctx.request.fetch(base + '/api' + path, {
        method,
        data,
        headers: token ? { Authorization: 'Bearer ' + token } : {},
      })
      assert(r.ok(), `${method} ${path} -> ${r.status()}`)
      return r.json()
    }

    await api('POST', '/auth/register', creds)
    token = (await api('POST', '/auth/login', { username: creds.username, password: creds.password })).access_token

    const today = (await api('GET', '/mobile/training?days=7&limit=20')).as_of
    const day = (offset) => new Date(Date.parse(today) + offset * 86400000).toISOString().slice(0, 10)
    const start_date = day(-6), end_date = day(20)
    const { id: cycle_id } = await api('POST', '/training-cycles', { name: '2027 春季半马备赛', start_date, end_date })
    const { id: block_id } = await api('POST', '/training-blocks', { cycle_id, block_name: '基础周', week_index: 1, sort_order: 1, start_date, end_date: today })
    await api('POST', '/training-blocks', { cycle_id, block_name: '强化周', week_index: 2, sort_order: 2, start_date: day(1), end_date: day(7) })
    await api('POST', '/training-cycles/' + cycle_id + '/activate', { effective_start_date: start_date })

    const workouts = [
      [-6, 8, 'easy', 345, 142, 3],
      [-4, 10, 'tempo', 288, 162, 6],
      [-2, 6, 'recovery', 368, 134, 2],
      [-1, 14, 'long_run', 326, 151, 5],
      [0, 8, 'easy', 338, 145, 4],
    ]
    for (const [idx, [off, km, type, paceS, hr, rpe]] of workouts.entries()) {
      const w = await api('POST', '/planned-workouts', {
        cycle_id,
        block_id,
        workout_date: day(off),
        planned_content: `${type === 'tempo' ? '节奏跑' : type === 'long_run' ? '长距离有氧' : type === 'recovery' ? '恢复跑' : '轻松跑'} ${km} km`,
        planned_distance_km: km,
        main_type_normalized: type,
        sort_order: idx + 1,
      })
      await api('PUT', '/workout-logs/' + w.id, {
        actual_distance_km: km,
        actual_duration_seconds: Math.round(km * paceS),
        avg_pace_seconds_per_km: paceS,
        avg_heart_rate: hr,
        rpe,
        status_normalized: 'completed_normal',
      })
    }
    await api('POST', '/planned-workouts', {
      cycle_id,
      block_id,
      workout_date: day(2),
      planned_content: '间歇跑 5×800m',
      planned_distance_km: 9,
      main_type_normalized: 'interval_speed',
      sort_order: 10,
    })

    // Login through UI
    await p.goto(base + '/#/pages/auth/login')
    await p.locator('.login-title').waitFor()
    await p.screenshot({ path: folder + '/audit-login-1440.png' })
    await p.locator('.username-field input').fill(creds.username)
    await p.locator('.password-field input').fill(creds.password)
    await Promise.all([
      p.waitForResponse((r) => r.url().endsWith('/auth/me') && r.ok()),
      p.locator('.login-form .primary').click(),
    ])
    await p.waitForTimeout(1000)

    const setTheme = async (mode, accent) => {
      await p.evaluate(({ m, a }) => {
        try {
          localStorage.setItem('gaitlogic.unified.appearance.v71', JSON.stringify({ data: { mode: m, accent: a, reduced: false }, type: 'object' }))
        } catch {}
      }, { m: mode, a: accent })
    }

    const go = async (route, waitSel) => {
      await p.goto(base + '/#/pages/' + route)
      await p.locator(waitSel || '.page').first().waitFor()
      await p.waitForLoadState('networkidle')
      await p.waitForTimeout(350)
    }

    // Light + Orange (default) screenshots at 1440, 1920, 390
    await setTheme('light', 'orange')
    await go('today/index', '.today-plan')
    await p.setViewportSize({ width: 1440, height: 920 })
    await p.waitForTimeout(250)
    await p.screenshot({ path: folder + '/audit-today-light-1440.png' })
    await p.setViewportSize({ width: 1920, height: 1080 })
    await p.waitForTimeout(250)
    await p.screenshot({ path: folder + '/audit-today-light-1920.png' })
    await p.setViewportSize({ width: 390, height: 844 })
    await p.waitForTimeout(250)
    await p.screenshot({ path: folder + '/audit-today-light-390.png' })

    // Verify no mobile uni-page-head visible on desktop subpage
    await p.setViewportSize({ width: 1440, height: 920 })
    await go('workspace/pace')
    const headHeight = await p.evaluate(() => {
      const h = document.querySelector('uni-page-head')
      return h ? h.getBoundingClientRect().height : 0
    })
    assert.equal(headHeight, 0, 'Desktop subpage must hide uni-page-head, got height ' + headHeight)
    await p.screenshot({ path: folder + '/audit-pace-light-1440.png' })

    // Dark + Teal theme check
    await setTheme('dark', 'teal')
    await p.reload()
    await go('today/index', '.today-plan')
    const darkBg = await p.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--bg').trim())
    const tealAccent = await p.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--a').trim())
    console.log('DARK_TEAL_TOKENS', { darkBg, tealAccent })
    await p.screenshot({ path: folder + '/audit-today-dark-teal-1440.png' })
    await p.setViewportSize({ width: 390, height: 844 })
    await p.waitForTimeout(250)
    await p.screenshot({ path: folder + '/audit-today-dark-teal-390.png' })

    // Training dark + teal
    await p.setViewportSize({ width: 1440, height: 920 })
    await go('training/index', '.hero-mileage-card')
    await p.screenshot({ path: folder + '/audit-training-dark-teal-1440.png' })

    // Back to Light + Blue for Profile & Tools check
    await setTheme('light', 'blue')
    await p.reload()
    await go('profile/index', '.profile-identity')
    await p.screenshot({ path: folder + '/audit-profile-blue-1440.png' })
    await go('tools/index', '.calc-grid')
    await p.screenshot({ path: folder + '/audit-tools-blue-1440.png' })

    // Reset to default Light + Orange and check Gilo + Calendar
    await setTheme('light', 'orange')
    await p.reload()
    await go('training/index', '.hero-mileage-card')
    await p.screenshot({ path: folder + '/audit-training-light-1440.png' })
    await p.getByText('日历', { exact: true }).first().click()
    await p.locator('.calendar-workspace').waitFor()
    await p.waitForTimeout(400)
    await p.screenshot({ path: folder + '/audit-calendar-light-1440.png' })

    await go('coach/index', '.chat-shell')
    await p.screenshot({ path: folder + '/audit-coach-light-1440.png' })
    await p.setViewportSize({ width: 390, height: 844 })
    await p.waitForTimeout(250)
    await p.screenshot({ path: folder + '/audit-coach-light-390.png' })

    console.log('VISUAL_AUDIT_DONE', { issuesCount: issues.length, issues })
  } finally {
    await browser.close()
  }
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
