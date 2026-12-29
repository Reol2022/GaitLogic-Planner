/* eslint-disable no-console */
/**
 * GaitLogic Phase 2.4 — Web Home Workbench Visual & Scenario Audit
 *
 * Usage:
 *   node apps/web/scripts/phase24_home_audit.cjs --phase before
 *   node apps/web/scripts/phase24_home_audit.cjs --phase after
 */
const fs = require('node:fs')
const path = require('node:path')
const pw = require(path.resolve(__dirname, '../../../mobile/node_modules/playwright'))

const args = process.argv.slice(2)
const phaseIdx = args.indexOf('--phase')
const PHASE = phaseIdx >= 0 && args[phaseIdx + 1] ? args[phaseIdx + 1] : 'after'
const WEB_URL = process.env.WEB_URL || 'http://127.0.0.1:5175'
const OUT_DIR = path.resolve(__dirname, '../evidence/phase24', PHASE)
const DEMO_USER = 'v71_preview'
const DEMO_PASS = 'PreviewPass!2026'

fs.mkdirSync(OUT_DIR, { recursive: true })

function findChrome() {
  return [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files\\Microsoft\\Edge\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  ].find((p) => fs.existsSync(p))
}

async function login(page) {
  await page.goto(`${WEB_URL}/login`, { waitUntil: 'networkidle' })
  await page.fill('input[type="text"], input[placeholder*="用户名"], input[placeholder*="账号"]', DEMO_USER)
  await page.fill('input[type="password"]', DEMO_PASS)
  await page.click('button[type="submit"], button.el-button--primary, button.gl-btn-primary')
  await page.waitForURL('**/today**', { timeout: 20000 })
  await page.waitForTimeout(900)
}

async function waitWorkbenchSettled(page) {
  await page.waitForSelector('.gl-today', { timeout: 15000 })
  await page.waitForTimeout(800)
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))))
}

async function dismissToasts(page) {
  await page.evaluate(() => {
    document.querySelectorAll('.el-message').forEach((el) => el.remove())
  })
}

async function measureOverflow(page) {
  return page.evaluate(() => {
    const doc = document.documentElement
    const stage = document.querySelector('.gl-scroll-stage')
    return {
      docOverflow: Math.max(0, doc.scrollWidth - doc.clientWidth),
      stageOverflow: stage ? Math.max(0, stage.scrollWidth - stage.clientWidth) : 0,
      scrollWidth: doc.scrollWidth,
      clientWidth: doc.clientWidth,
    }
  })
}

async function setDarkMode(page, dark) {
  const isDark = await page.evaluate(() => document.documentElement.classList.contains('is-dark') || document.documentElement.dataset.theme === 'dark')
  if (isDark === dark) return
  const toggleBtn = page.locator('button[aria-label*="主题"]')
  const count = await toggleBtn.count()
  if (count > 0) {
    for (let i = 0; i < count; i++) {
      const label = await toggleBtn.nth(i).getAttribute('aria-label')
      if (label && (label.includes('浅色') || label.includes('深色'))) {
        await toggleBtn.nth(i).click()
        await page.waitForTimeout(450)
        return
      }
    }
  }
}

async function runBefore(browser) {
  const report = { phase: 'before', webUrl: WEB_URL, viewports: {}, pageErrors: [] }
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await ctx.newPage()
  page.on('pageerror', (err) => report.pageErrors.push(String(err)))

  await login(page)
  await waitWorkbenchSettled(page)
  await dismissToasts(page)

  const shots = [
    { name: 'before-desktop-1440.png', width: 1440, height: 900 },
    { name: 'before-laptop-1280.png', width: 1280, height: 800 },
    { name: 'before-tablet-820.png', width: 820, height: 1180 },
    { name: 'before-mobile-390.png', width: 390, height: 844 },
  ]
  for (const s of shots) {
    await page.setViewportSize({ width: s.width, height: s.height })
    await page.waitForTimeout(500)
    await dismissToasts(page)
    report.viewports[s.name] = await measureOverflow(page)
    await page.screenshot({ path: path.join(OUT_DIR, s.name), fullPage: s.width <= 820 })
  }
  await ctx.close()
  fs.writeFileSync(path.join(OUT_DIR, 'phase24-audit.json'), JSON.stringify(report, null, 2))
  console.log(JSON.stringify(report, null, 2))
}

async function runAfter(browser) {
  const report = {
    phase: 'after',
    webUrl: WEB_URL,
    viewports: {},
    checks: {},
    scenarios: {},
    pageErrors: [],
    consoleErrors: [],
  }

  // 1) Desktop & Responsive Multi-Viewport Audit
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await ctx.newPage()
  page.on('pageerror', (err) => report.pageErrors.push(String(err)))
  page.on('console', (msg) => {
    if (msg.type() === 'error') report.consoleErrors.push(msg.text())
  })

  await login(page)
  await waitWorkbenchSettled(page)
  await dismissToasts(page)

  // Check duplicate sync card removed & header sync present
  report.checks.noOldSyncCard = (await page.locator('.gl-area-sync').count()) === 0
  report.checks.headerSyncVisible = await page.locator('.gl-sync-pill-header').isVisible()
  report.checks.headerSyncText = (await page.locator('.gl-sync-pill-header').innerText()).trim()
  report.checks.hasKpiStrip = (await page.locator('.gl-wb-kpi-card').count()) === 4
  report.checks.hasRollingMileageCard = (await page.locator('.gl-mileage-hero').count()) === 1
  report.checks.hasRecentActivities = (await page.locator('.gl-recent-act-row').count()) >= 1
  report.checks.recentActivityCount = await page.locator('.gl-recent-act-row').count()
  report.checks.hasWeeklyReviewCard = (await page.locator('.gl-area-review').count()) === 1
  report.checks.coachCopy = (await page.locator('.gl-coach-copy').innerText()).trim()
  report.checks.coachCopyHasChinese = /[\u4e00-\u9fff]/.test(report.checks.coachCopy)
  report.checks.coachCopyNoRawUpperEnum = !/\b[A-Z]{2,}_[A-Z0-9_]+\b/.test(report.checks.coachCopy)

  // Measure column ratio at 1440px
  report.checks.desktopColumnRatio = await page.evaluate(() => {
    const main = document.querySelector('.gl-wb-col--main')
    const side = document.querySelector('.gl-wb-col--side')
    if (!main || !side) return null
    const mw = main.getBoundingClientRect().width
    const sw = side.getBoundingClientRect().width
    const total = mw + sw
    return {
      mainWidth: Math.round(mw),
      sideWidth: Math.round(sw),
      ratio: `${Math.round((mw / total) * 100)}:${Math.round((sw / total) * 100)}`,
    }
  })

  // Capture desktop 1440 light (viewport + scrolled lower section)
  report.viewports['1440x900'] = await measureOverflow(page)
  await page.waitForSelector('.gl-mileage-hero canvas', { timeout: 5000 }).catch(() => {})
  await page.waitForTimeout(400)
  await page.screenshot({ path: path.join(OUT_DIR, 'after-desktop-1440-light.png'), fullPage: false })
  await page.evaluate(() => {
    const stage = document.querySelector('.gl-scroll-stage')
    if (stage) stage.scrollTop = 580
  })
  await page.waitForTimeout(350)
  await page.screenshot({ path: path.join(OUT_DIR, 'after-desktop-1440-lower.png'), fullPage: false })
  await page.evaluate(() => {
    const stage = document.querySelector('.gl-scroll-stage')
    if (stage) stage.scrollTop = 0
  })
  await page.waitForTimeout(250)

  // Capture desktop 1920 wide
  await page.setViewportSize({ width: 1920, height: 1080 })
  await page.waitForTimeout(500)
  report.viewports['1920x1080'] = await measureOverflow(page)
  await page.screenshot({ path: path.join(OUT_DIR, 'after-wide-1920.png'), fullPage: false })

  // Back to 1440 for dark mode + chart toggle + drawer + date switch
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.waitForTimeout(450)
  await setDarkMode(page, true)
  await dismissToasts(page)
  await page.screenshot({ path: path.join(OUT_DIR, 'after-desktop-1440-dark.png'), fullPage: false })
  await setDarkMode(page, false)
  await page.waitForTimeout(350)

  // 7d <-> 28d toggle: verify canvas count stays 1 and KPI 7d value unchanged
  const kpi7Before = (await page.locator('.gl-wb-kpi-card').nth(1).locator('.gl-metric__value').innerText()).trim()
  const mobileTrainingCalls = []
  const onReq = (req) => {
    const u = req.url()
    if (u.includes('/api/mobile/training') || u.includes('/api/mobile/series')) mobileTrainingCalls.push(u)
  }
  page.on('request', onReq)
  await page.locator('.gl-mileage-hero button[role="tab"]', { hasText: '28天' }).click()
  await page.waitForSelector('.gl-mileage-hero canvas', { timeout: 5000 }).catch(() => {})
  await page.waitForTimeout(900)
  await page.evaluate(() => {
    const stage = document.querySelector('.gl-scroll-stage')
    if (stage) stage.scrollTop = 440
  })
  await page.waitForTimeout(300)
  const kpi7After28 = (await page.locator('.gl-wb-kpi-card').nth(1).locator('.gl-metric__value').innerText()).trim()
  const canvasCount28 = await page.locator('.gl-mileage-hero canvas').count()
  await page.screenshot({ path: path.join(OUT_DIR, 'after-desktop-1440-28d.png'), fullPage: false })
  await page.evaluate(() => {
    const stage = document.querySelector('.gl-scroll-stage')
    if (stage) stage.scrollTop = 0
  })
  await page.waitForTimeout(200)
  const callsAfter28 = mobileTrainingCalls.length
  await page.locator('.gl-mileage-hero button[role="tab"]', { hasText: '7天' }).click()
  await page.waitForTimeout(450)
  const callsAfterBack7 = mobileTrainingCalls.length
  page.off('request', onReq)
  report.checks.rangeToggle = {
    kpi7Before,
    kpi7After28,
    kpi7Unchanged: kpi7Before === kpi7After28,
    canvasCount28,
    callsDuring28d: callsAfter28,
    callsDuringBack7dCacheHit: callsAfterBack7 - callsAfter28,
  }

  // Click recent activity to open ActivityDetailDrawer
  if ((await page.locator('.gl-recent-act-row').count()) > 0) {
    await page.locator('.gl-recent-act-row').first().click()
    await page.waitForTimeout(550)
    report.checks.activityDrawerOpened = await page.locator('.el-drawer').isVisible()
    await page.screenshot({ path: path.join(OUT_DIR, 'after-activity-drawer-1440.png'), fullPage: false })
    await page.keyboard.press('Escape')
    await page.waitForTimeout(350)
  }

  // Date stepping (prev day -> jump today)
  await page.locator('button[aria-label="前一天"]').click()
  await page.waitForTimeout(650)
  report.checks.dateSteppedBack = await page.locator('.gl-today-jump').isVisible()
  await page.locator('.gl-today-jump').click()
  await page.waitForTimeout(650)
  report.checks.dateJumpedToday = !(await page.locator('.gl-today-jump').isVisible())

  // Laptop 1280x800
  await page.setViewportSize({ width: 1280, height: 800 })
  await page.waitForTimeout(450)
  await dismissToasts(page)
  report.viewports['1280x800'] = await measureOverflow(page)
  await page.screenshot({ path: path.join(OUT_DIR, 'after-laptop-1280.png'), fullPage: false })

  // Tablet 1024x768 & 820x1180
  await page.setViewportSize({ width: 1024, height: 768 })
  await page.waitForTimeout(450)
  report.viewports['1024x768'] = await measureOverflow(page)
  await page.screenshot({ path: path.join(OUT_DIR, 'after-tablet-1024.png'), fullPage: false })

  await page.setViewportSize({ width: 820, height: 1180 })
  await page.waitForTimeout(450)
  report.viewports['820x1180'] = await measureOverflow(page)
  await page.screenshot({ path: path.join(OUT_DIR, 'after-tablet-820.png'), fullPage: true })

  // Mobile 390x844 (light + dark + order verification + mobile sheet)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.waitForTimeout(550)
  await dismissToasts(page)
  report.viewports['390x844'] = await measureOverflow(page)
  report.checks.mobileSyncBtnVisible = await page.locator('.gl-mobile-sync-btn').isVisible()

  const mobileOrder = await page.evaluate(() => {
    const pick = (sel) => {
      const el = document.querySelector(sel)
      return el ? Math.round(el.getBoundingClientRect().top) : null
    }
    return {
      today: pick('.gl-area-today'),
      coach: pick('.gl-area-coach'),
      recovery: pick('.gl-area-recovery'),
      kpi: pick('.gl-kpi-row'),
      mileage: pick('.gl-area-mileage'),
      activities: pick('.gl-area-activities'),
      upcoming: pick('.gl-area-upcoming'),
      review: pick('.gl-area-review'),
      viewportHeight: window.innerHeight,
    }
  })
  report.checks.mobileOrder = mobileOrder
  report.checks.mobileOrderValid =
    mobileOrder.today != null &&
    mobileOrder.coach != null &&
    mobileOrder.recovery != null &&
    mobileOrder.kpi != null &&
    mobileOrder.mileage != null &&
    mobileOrder.activities != null &&
    mobileOrder.upcoming != null &&
    mobileOrder.review != null &&
    mobileOrder.today < mobileOrder.coach &&
    mobileOrder.coach < mobileOrder.recovery &&
    mobileOrder.recovery < mobileOrder.kpi &&
    mobileOrder.kpi < mobileOrder.mileage &&
    mobileOrder.mileage < mobileOrder.activities &&
    mobileOrder.activities < mobileOrder.upcoming &&
    mobileOrder.upcoming < mobileOrder.review &&
    mobileOrder.kpi > 400

  await page.screenshot({ path: path.join(OUT_DIR, 'after-mobile-390-light.png'), fullPage: false })
  await page.screenshot({ path: path.join(OUT_DIR, 'after-mobile-390-full.png'), fullPage: true })
  await setDarkMode(page, true)
  await page.waitForTimeout(350)
  await page.screenshot({ path: path.join(OUT_DIR, 'after-mobile-390-dark.png'), fullPage: false })
  await setDarkMode(page, false)

  // Mobile activity drawer -> BottomSheet check
  if ((await page.locator('.gl-recent-act-row').count()) > 0) {
    await page.locator('.gl-recent-act-row').first().scrollIntoViewIfNeeded()
    await page.locator('.gl-recent-act-row').first().click()
    await page.waitForTimeout(450)
    report.checks.mobileActivityBottomSheet = await page.locator('.gl-sheet-box').isVisible()
    await page.screenshot({ path: path.join(OUT_DIR, 'after-mobile-activity-sheet-390.png'), fullPage: false })
    await page.locator('.gl-sheet-close').click().catch(() => {})
    await page.waitForTimeout(300)
  }

  await ctx.close()

  // 2) Scenario: No planned workout, WITH actual activity
  {
    const sctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    const sp = await sctx.newPage()
    sp.on('pageerror', (err) => report.pageErrors.push(`unplanned:${err}`))
    await sp.route('**/api/today**', (route) => {
      route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
    })
    await sp.route('**/api/mobile/activities**', async (route) => {
      const resp = await route.fetch()
      const data = await resp.json()
      const todayIso = data.as_of || new Date().toISOString().slice(0, 10)
      const items = [
        {
          id: 'synth-unplanned-1',
          record_ref: 'external_activity:999001',
          activity_ref: 'external_activity:999001',
          workout_log_id: null,
          planned_workout_id: null,
          date: todayIso,
          start_time_local: `${todayIso}T07:15:00`,
          timezone: 'Asia/Shanghai',
          title: '晨间计划外轻松跑',
          training_type: 'easy',
          planned_training_type: null,
          distance_km: 6.45,
          duration_seconds: 2080,
          average_pace_seconds_per_km: 322,
          average_heart_rate: 142,
          rpe: null,
          source: 'garmin',
          association_status: 'unlinked_activity',
          is_unplanned: true,
          linked_activity_count: 1,
        },
        ...(data.items || []),
      ]
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ...data, items }) })
    })
    await login(sp)
    await waitWorkbenchSettled(sp)
    await dismissToasts(sp)
    const heroText = await sp.locator('.gl-area-today').innerText()
    report.scenarios.unplannedWithActivity = {
      showsNoPlan: heroText.includes('无排课'),
      showsActualActivity: heroText.includes('晨间计划外轻松跑') && heroText.includes('6.45'),
      coachMentionsActivity: (await sp.locator('.gl-coach-copy').innerText()).includes('活动'),
    }
    await sp.screenshot({ path: path.join(OUT_DIR, 'scenario-unplanned-with-activity-1440.png'), fullPage: false })
    await sctx.close()
  }

  // 3) Scenario: No planned workout, NO activity, Low/missing recovery data
  {
    const sctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    const sp = await sctx.newPage()
    sp.on('pageerror', (err) => report.pageErrors.push(`empty:${err}`))
    await sp.route('**/api/today**', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: '[]' }))
    await sp.route('**/api/mobile/activities**', (route) => {
      const todayIso = new Date().toISOString().slice(0, 10)
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          as_of: todayIso,
          range_start: todayIso,
          range_end: todayIso,
          items: [],
          summary: { total_activities: 0, completed_workout_logs: 0, total_distance_km: 0, unresolved_activity_count: 0 },
        }),
      })
    })
    await sp.route('**/api/training-readiness/today**', (route) => {
      route.fulfill({ status: 200, contentType: 'application/json', body: 'null' })
    })
    await login(sp)
    await waitWorkbenchSettled(sp)
    await dismissToasts(sp)
    const recoveryText = await sp.locator('.gl-area-recovery').innerText()
    report.scenarios.emptyAndMissingRecovery = {
      showsNoPlan: (await sp.locator('.gl-area-today').innerText()).includes('暂无训练课表'),
      showsNoActivityEmpty: (await sp.locator('.gl-area-activities').innerText()).includes('暂无'),
      honestMissingRecovery: recoveryText.includes('不会') || recoveryText.includes('暂未记录') || recoveryText.includes('数据不足'),
    }
    await sp.screenshot({ path: path.join(OUT_DIR, 'scenario-empty-missing-recovery-1440.png'), fullPage: false })
    await sctx.close()
  }

  // 4) Scenario: Load error + Retry recovery
  {
    const sctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    const sp = await sctx.newPage()
    sp.on('pageerror', (err) => report.pageErrors.push(`err:${err}`))
    let failOnce = true
    await sp.route('**/api/today**', (route) => {
      if (failOnce) {
        route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ detail: 'Simulated error' }) })
        return
      }
      route.continue()
    })
    await login(sp)
    await waitWorkbenchSettled(sp)
    const errVisible = await sp.locator('.gl-alert-bar--err').isVisible()
    failOnce = false
    if (errVisible) {
      await sp.locator('.gl-alert-bar--err button', { hasText: '重试' }).click()
      await sp.waitForTimeout(900)
    }
    const errCleared = !(await sp.locator('.gl-alert-bar--err').isVisible())
    report.scenarios.loadErrorAndRetry = { errVisible, errCleared }
    await sp.screenshot({ path: path.join(OUT_DIR, 'scenario-after-retry-1440.png'), fullPage: false })
    await sctx.close()
  }

  fs.writeFileSync(path.join(OUT_DIR, 'phase24-audit.json'), JSON.stringify(report, null, 2))
  console.log(JSON.stringify(report, null, 2))
}

;(async () => {
  const browser = await pw.chromium.launch({
    headless: true,
    executablePath: findChrome(),
    args: ['--disable-gpu-sandbox', '--no-sandbox'],
  })
  try {
    if (PHASE === 'before') await runBefore(browser)
    else await runAfter(browser)
  } finally {
    await browser.close()
  }
})().catch((err) => {
  console.error(err)
  process.exit(1)
})
