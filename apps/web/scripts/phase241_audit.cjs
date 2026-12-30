/* eslint-disable no-console */
/**
 * GaitLogic Phase 2.4.1 — Responsive Layout & Data Presentation Audit
 *
 * Usage:
 *   node apps/web/scripts/phase241_audit.cjs --phase before
 *   node apps/web/scripts/phase241_audit.cjs --phase after
 */
const fs = require('node:fs')
const path = require('node:path')
const pw = require(path.resolve(__dirname, '../../../mobile/node_modules/playwright'))

const args = process.argv.slice(2)
const phaseIdx = args.indexOf('--phase')
const PHASE = phaseIdx >= 0 && args[phaseIdx + 1] ? args[phaseIdx + 1] : 'after'
const WEB_URL = process.env.WEB_URL || 'http://127.0.0.1:5175'
const OUT_DIR = path.resolve(__dirname, '../evidence/phase241', PHASE)
const DEMO_USER = 'v71_preview'
const DEMO_PASS = 'PreviewPass!2026'

fs.mkdirSync(OUT_DIR, { recursive: true })

const VIEWPORTS = [
  { width: 320, height: 640 },
  { width: 360, height: 780 },
  { width: 390, height: 844 },
  { width: 430, height: 932 },
  { width: 768, height: 1024 },
  { width: 1280, height: 800 },
  { width: 1440, height: 900 },
  { width: 1920, height: 1080 },
]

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
  await page.waitForURL('**/today**', { timeout: 25000 })
  await page.waitForSelector('.gl-today', { timeout: 15000 })
  await page.waitForTimeout(900)
}

async function dismissToasts(page) {
  await page.evaluate(() => {
    document.querySelectorAll('.el-message').forEach((el) => el.remove())
  })
}

async function settle(page, ms = 500) {
  await page.waitForTimeout(ms)
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))))
}

async function measureToday(page) {
  return page.evaluate(() => {
    const doc = document.documentElement
    const stage = document.querySelector('.gl-scroll-stage')
    const inner = document.querySelector('.gl-stage-inner')
    const innerRect = inner ? inner.getBoundingClientRect() : null
    const innerStyle = inner ? getComputedStyle(inner) : null
    const padL = innerStyle ? parseFloat(innerStyle.paddingLeft) || 0 : 0
    const padR = innerStyle ? parseFloat(innerStyle.paddingRight) || 0 : 0
    const availableW = innerRect ? Math.round(innerRect.width - padL - padR) : 0

    const selectors = [
      '.gl-area-today',
      '.gl-area-coach',
      '.gl-area-recovery',
      '.gl-kpi-row',
      '.gl-area-mileage',
      '.gl-area-activities',
      '.gl-area-upcoming',
      '.gl-area-review',
    ]
    const cards = {}
    for (const sel of selectors) {
      const el = document.querySelector(sel)
      if (!el) continue
      const r = el.getBoundingClientRect()
      cards[sel] = {
        width: Math.round(r.width),
        left: Math.round(r.left),
        right: Math.round(r.right),
        deltaFromAvailable: availableW ? Math.round(r.width - availableW) : 0,
      }
    }

    const kpiCards = Array.from(document.querySelectorAll('.gl-wb-kpi-card')).map((el) => {
      const r = el.getBoundingClientRect()
      return {
        x: Math.round(r.left),
        y: Math.round(r.top),
        w: Math.round(r.width),
        h: Math.round(r.height),
      }
    })

    const footer = document.querySelector('.site-filing-footer')
    const dock = document.querySelector('.gl-mobile-dock')
    let footerOcclusion = null
    if (stage && footer && dock) {
      const prevTop = stage.scrollTop
      stage.scrollTop = stage.scrollHeight
      const fr = footer.getBoundingClientRect()
      const dr = dock.getBoundingClientRect()
      footerOcclusion = {
        footerBottom: Math.round(fr.bottom),
        dockTop: Math.round(dr.top),
        occludedPx: Math.max(0, Math.round(fr.bottom - dr.top)),
        footerHeight: Math.round(fr.height),
      }
      stage.scrollTop = prevTop
    }

    return {
      docOverflow: Math.max(0, doc.scrollWidth - doc.clientWidth),
      stageOverflow: stage ? Math.max(0, stage.scrollWidth - stage.clientWidth) : 0,
      availableWidth: availableW,
      cards,
      kpiCards,
      footerOcclusion,
      coachHasEvalLabel: (document.querySelector('.gl-area-coach')?.textContent || '').includes('评估依据'),
      coachHasInfoLabel: (document.querySelector('.gl-area-coach')?.textContent || '').includes('信息提示'),
      recoveryHasDetailBtn: Boolean(document.querySelector('.gl-rs-detail-btn')),
    }
  })
}

async function measureGeneric(page) {
  return page.evaluate(() => {
    const doc = document.documentElement
    const stage = document.querySelector('.gl-scroll-stage')
    const footer = document.querySelector('.site-filing-footer')
    const dock = document.querySelector('.gl-mobile-dock')
    let footerOcclusion = null
    if (stage && footer && dock) {
      const prevTop = stage.scrollTop
      stage.scrollTop = stage.scrollHeight
      const fr = footer.getBoundingClientRect()
      const dr = dock.getBoundingClientRect()
      footerOcclusion = {
        footerBottom: Math.round(fr.bottom),
        dockTop: Math.round(dr.top),
        occludedPx: Math.max(0, Math.round(fr.bottom - dr.top)),
      }
      stage.scrollTop = prevTop
    }
    return {
      docOverflow: Math.max(0, doc.scrollWidth - doc.clientWidth),
      stageOverflow: stage ? Math.max(0, stage.scrollWidth - stage.clientWidth) : 0,
      footerOcclusion,
    }
  })
}

async function measureTools(page) {
  return page.evaluate(() => {
    const base = {
      docOverflow: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
      coreCount: document.querySelectorAll('[aria-label="核心工具"] a').length,
      hasOpenToolText: (document.querySelector('[aria-label="核心工具"]')?.textContent || '').includes('打开工具'),
      hasTagChips: document.querySelectorAll('.gl-core-tag').length,
      coreRects: Array.from(document.querySelectorAll('[aria-label="核心工具"] a')).map((el) => {
        const r = el.getBoundingClientRect()
        return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) }
      }),
    }
    return base
  })
}

async function setDarkMode(page, dark) {
  const isDark = await page.evaluate(
    () => document.documentElement.classList.contains('is-dark') || document.documentElement.dataset.theme === 'dark',
  )
  if (isDark === dark) return
  const toggleBtn = page.locator('button[aria-label*="主题"]')
  const count = await toggleBtn.count()
  for (let i = 0; i < count; i++) {
    const label = await toggleBtn.nth(i).getAttribute('aria-label')
    if (label && (label.includes('浅色') || label.includes('深色'))) {
      await toggleBtn.nth(i).click()
      await page.waitForTimeout(450)
      return
    }
  }
}

async function run() {
  const executablePath = findChrome()
  const browser = await pw.chromium.launch({
    headless: true,
    ...(executablePath ? { executablePath } : {}),
  })

  const report = {
    phase: PHASE,
    webUrl: WEB_URL,
    timestamp: new Date().toISOString(),
    today: {},
    trainingOverview: {},
    trainingCalendar: {},
    trainingActivities: {},
    tools: {},
    extraChecks: {},
    pageErrors: [],
    consoleErrors: [],
  }

  try {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    const page = await ctx.newPage()
    page.on('pageerror', (err) => report.pageErrors.push(String(err)))
    page.on('console', (msg) => {
      if (msg.type() === 'error') report.consoleErrors.push(msg.text())
    })

    await login(page)
    await dismissToasts(page)

    // 1) /today across all 8 viewports
    for (const vp of VIEWPORTS) {
      await page.setViewportSize(vp)
      await settle(page, 450)
      await dismissToasts(page)
      report.today[`${vp.width}x${vp.height}`] = await measureToday(page)
      await page.screenshot({
        path: path.join(OUT_DIR, `today-${vp.width}.png`),
        fullPage: false,
      })
      if (vp.width === 390) {
        await page.evaluate(() => {
          const s = document.querySelector('.gl-scroll-stage')
          if (s) s.scrollTop = s.scrollHeight
        })
        await settle(page, 350)
        await page.screenshot({
          path: path.join(OUT_DIR, 'today-390-bottom.png'),
          fullPage: false,
        })
        await page.evaluate(() => {
          const s = document.querySelector('.gl-scroll-stage')
          if (s) s.scrollTop = 620
        })
        await settle(page, 350)
        await page.screenshot({
          path: path.join(OUT_DIR, 'today-390-mid.png'),
          fullPage: false,
        })
        await page.evaluate(() => {
          const s = document.querySelector('.gl-scroll-stage')
          if (s) s.scrollTop = 0
        })
      }
      if (vp.width === 320) {
        await page.evaluate(() => {
          const s = document.querySelector('.gl-scroll-stage')
          if (s) s.scrollTop = s.scrollHeight
        })
        await settle(page, 300)
        await page.screenshot({
          path: path.join(OUT_DIR, 'today-320-bottom.png'),
          fullPage: false,
        })
        await page.evaluate(() => {
          const s = document.querySelector('.gl-scroll-stage')
          if (s) s.scrollTop = 0
        })
      }
    }

    // 2) /training-calendar?tab=overview across key viewports
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto(`${WEB_URL}/training-calendar?tab=overview`, { waitUntil: 'networkidle' })
    await settle(page, 900)
    await dismissToasts(page)
    report.extraChecks.overviewHasSeparateTrendChart = (await page.locator('.gl-chart-head h3', { hasText: '跑量趋势' }).count()) > 0
    for (const vp of [{ width: 320, height: 640 }, { width: 390, height: 844 }, { width: 768, height: 1024 }, { width: 1280, height: 800 }, { width: 1440, height: 900 }, { width: 1920, height: 1080 }]) {
      await page.setViewportSize(vp)
      await settle(page, 450)
      report.trainingOverview[`${vp.width}x${vp.height}`] = await measureGeneric(page)
      if ([320, 390, 768, 1440].includes(vp.width)) {
        await page.screenshot({
          path: path.join(OUT_DIR, `training-overview-${vp.width}.png`),
          fullPage: false,
        })
      }
    }

    // Toggle 28d and line mode on "after" phase
    if (PHASE === 'after') {
      await page.setViewportSize({ width: 390, height: 844 })
      await settle(page, 300)
      const tab28 = page.locator('.gl-mileage-hero button[role="tab"]', { hasText: '28天' })
      if ((await tab28.count()) > 0) {
        await tab28.click()
        await settle(page, 700)
        await page.screenshot({ path: path.join(OUT_DIR, 'training-overview-390-28d.png'), fullPage: false })
      }
      const lineBtn = page.locator('.gl-mileage-hero button[role="tab"]', { hasText: '折线' })
      if ((await lineBtn.count()) > 0) {
        await lineBtn.click()
        await settle(page, 500)
        await page.screenshot({ path: path.join(OUT_DIR, 'training-overview-390-line.png'), fullPage: false })
      }
      await page.setViewportSize({ width: 1440, height: 900 })
      await settle(page, 400)
      await page.screenshot({ path: path.join(OUT_DIR, 'training-overview-1440-28d-line.png'), fullPage: false })
    }

    // 3) /training-calendar?tab=calendar
    await page.goto(`${WEB_URL}/training-calendar?tab=calendar`, { waitUntil: 'networkidle' })
    await settle(page, 900)
    await dismissToasts(page)
    for (const vp of [{ width: 320, height: 640 }, { width: 390, height: 844 }, { width: 768, height: 1024 }, { width: 1440, height: 900 }]) {
      await page.setViewportSize(vp)
      await settle(page, 450)
      report.trainingCalendar[`${vp.width}x${vp.height}`] = await measureGeneric(page)
      await page.screenshot({
        path: path.join(OUT_DIR, `training-calendar-${vp.width}.png`),
        fullPage: false,
      })
    }

    // 4) /training-calendar?tab=records
    await page.goto(`${WEB_URL}/training-calendar?tab=records`, { waitUntil: 'networkidle' })
    await settle(page, 900)
    await dismissToasts(page)
    for (const vp of [{ width: 320, height: 640 }, { width: 390, height: 844 }, { width: 768, height: 1024 }, { width: 1280, height: 800 }, { width: 1440, height: 900 }]) {
      await page.setViewportSize(vp)
      await settle(page, 450)
      report.trainingActivities[`${vp.width}x${vp.height}`] = await measureGeneric(page)
      if ([390, 1280, 1440].includes(vp.width)) {
        await page.screenshot({
          path: path.join(OUT_DIR, `training-activities-${vp.width}.png`),
          fullPage: false,
        })
      }
    }

    // 5) /tools
    await page.goto(`${WEB_URL}/tools`, { waitUntil: 'networkidle' })
    await settle(page, 700)
    await dismissToasts(page)
    for (const vp of VIEWPORTS) {
      await page.setViewportSize(vp)
      await settle(page, 350)
      report.tools[`${vp.width}x${vp.height}`] = await measureTools(page)
      if ([320, 390, 768, 1440].includes(vp.width)) {
        await page.screenshot({
          path: path.join(OUT_DIR, `tools-${vp.width}.png`),
          fullPage: false,
        })
      }
    }

    // 6) Dark mode & dynamic seed theme checks (after phase)
    if (PHASE === 'after') {
      await page.setViewportSize({ width: 1440, height: 900 })
      await page.goto(`${WEB_URL}/today`, { waitUntil: 'networkidle' })
      await settle(page, 700)
      await setDarkMode(page, true)
      await settle(page, 500)
      await page.screenshot({ path: path.join(OUT_DIR, 'today-1440-dark.png'), fullPage: false })

      await page.setViewportSize({ width: 390, height: 844 })
      await settle(page, 450)
      await page.screenshot({ path: path.join(OUT_DIR, 'today-390-dark.png'), fullPage: false })

      // Dynamic seed color switch via ThemeQuickPanel
      const paletteBtn = page.locator('button[aria-label="主题与玻璃设置"]')
      if ((await paletteBtn.count()) > 0) {
        await paletteBtn.first().click()
        await settle(page, 400)
        const swatch = page.locator('.gl-swatch').nth(2)
        if ((await swatch.count()) > 0) {
          await swatch.click()
          await settle(page, 450)
        }
        await page.keyboard.press('Escape')
        await settle(page, 350)
        await setDarkMode(page, false)
        await settle(page, 450)
        await page.screenshot({ path: path.join(OUT_DIR, 'today-390-dynamic-seed.png'), fullPage: false })
        // Capture unclassified TrainingTypeChart state with route interception
        await page.route('**/api/mobile/training**', async (route) => {
          const resp = await route.fetch()
          const json = await resp.json()
          if (Array.isArray(json.items)) {
            json.items = json.items.map((item) => ({ ...item, actual_training_type: null }))
          }
          await route.fulfill({ response: resp, json })
        })
        await page.goto(`${WEB_URL}/training-calendar?tab=overview`, { waitUntil: 'networkidle' })
        await settle(page, 800)
        report.extraChecks.unclassifiedStateVisible = (await page.locator('.gl-type-unclassified').count()) === 1
        report.extraChecks.unclassifiedHasNoDonutCanvas = (await page.locator('.gl-type-donut canvas').count()) === 0
        await page.setViewportSize({ width: 1440, height: 900 })
        await settle(page, 400)
        await page.screenshot({ path: path.join(OUT_DIR, 'training-type-unclassified-1440.png'), fullPage: false })
      }
    }

    await ctx.close()
  } finally {
    await browser.close()
  }

  fs.writeFileSync(path.join(OUT_DIR, 'audit-report.json'), JSON.stringify(report, null, 2))
  console.log(JSON.stringify(report, null, 2))
}

run().catch((err) => {
  console.error(err)
  process.exit(1)
})
