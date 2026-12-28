const fs = require('node:fs')
const path = require('node:path')
const pw = require(path.resolve(__dirname, '../../../mobile/node_modules/playwright'))

const BASE_URL = process.env.PREVIEW_URL || 'http://127.0.0.1:5174'
const OUT_DIR = path.resolve(__dirname, '../evidence')
const DEMO_USER = 'v71_preview'
const DEMO_PASS = 'PreviewPass!2026'
const WIDTHS = [320, 390, 430, 768, 1024, 1280, 1440, 1920, 2560]

fs.mkdirSync(OUT_DIR, { recursive: true })

async function measureFrameTimings(page, label, actionFn) {
  await page.evaluate(() => {
    window.__glFrames = []
    window.__glRecording = true
    let last = performance.now()
    const tick = (now) => {
      if (!window.__glRecording) return
      window.__glFrames.push(now - last)
      last = now
      requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
  })
  await actionFn()
  await page.waitForTimeout(450)
  const raw = await page.evaluate(() => {
    window.__glRecording = false
    return window.__glFrames || []
  })
  const frames = raw.slice(1).filter((n) => Number.isFinite(n) && n > 0)
  if (!frames.length) return { label, count: 0, avgFrameMs: null, p95FrameMs: null, maxFrameMs: null, droppedFrames: 0 }
  const sorted = [...frames].sort((a, b) => a - b)
  const avg = frames.reduce((s, v) => s + v, 0) / frames.length
  const p95 = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95))]
  const max = sorted[sorted.length - 1]
  const dropped = frames.filter((v) => v > 20).length
  return {
    label,
    count: frames.length,
    avgFrameMs: Number(avg.toFixed(2)),
    p95FrameMs: Number(p95.toFixed(2)),
    maxFrameMs: Number(max.toFixed(2)),
    droppedFrames: dropped,
  }
}

async function run() {
  const chromePath = [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  ].find((p) => fs.existsSync(p))
  const launchArgs = ['--no-sandbox', '--enable-webgl']
  const browser = await pw.chromium.launch({
    headless: true,
    ...(chromePath ? { executablePath: chromePath } : {}),
    args: launchArgs,
  })
  const errors = []
  const httpErrors = []
  let loggedIn = false
  const report = {
    baseUrl: BASE_URL,
    timestamp: new Date().toISOString(),
    browserArgs: launchArgs,
    widths: [],
    glassAudit: {},
    interactions: {},
    coachAudit: {},
    frameMetrics: [],
    httpErrors,
    consoleErrors: errors,
  }

  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    const page = await context.newPage()
    page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`))
    page.on('response', (res) => {
      const status = res.status()
      const url = res.url()
      if (status >= 400) {
        if (!loggedIn && status === 401 && url.includes('/api/auth/me')) return
        httpErrors.push({ status, url })
      }
    })
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        const txt = msg.text()
        if (!txt.includes('favicon')) errors.push(`console.error: ${txt}`)
      }
    })

    // 1. Login via real API UI (supports both /login page and AuthDialog modal mode)
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(500)
    await page.screenshot({ path: path.join(OUT_DIR, 'login-light-1440.png') })
    await page.locator('input[autocomplete="username"]').first().fill(DEMO_USER)
    await page.locator('input[autocomplete="current-password"], input[type="password"]').first().fill(DEMO_PASS)
    const submitBtn = page.locator('.auth-dialog button.auth-dialog-submit, button.auth-submit').first()
    await submitBtn.click()
    await page.waitForFunction(() => Boolean(localStorage.getItem('gaitlogic_access_token')), null, { timeout: 10000 })
    loggedIn = true
    await page.waitForTimeout(1000)
    if (!page.url().includes('/today')) {
      await page.goto(`${BASE_URL}/today`, { waitUntil: 'networkidle' })
    }
    await page.waitForLoadState('networkidle')
    await page.waitForTimeout(1000)

    // 2. Capture Light Desktop Today & test scroll blur linkage
    await page.screenshot({ path: path.join(OUT_DIR, 'today-light-1440.png') })
    const scrollAudit = await page.evaluate(async () => {
      const sc = document.querySelector('.gl-scroll-stage')
      const header = document.querySelector('.gl-scroll-header')
      const ambient = document.querySelector('.gl-ambient')
      const initialScrollP = getComputedStyle(document.querySelector('.gl-shell')).getPropertyValue('--scroll-p').trim()
      if (sc) sc.scrollTop = 180
      await new Promise((r) => setTimeout(r, 180))
      const afterScrollP = getComputedStyle(document.querySelector('.gl-shell')).getPropertyValue('--scroll-p').trim()
      const headerStyle = header ? getComputedStyle(header) : null
      const ambStyle = ambient ? getComputedStyle(ambient) : null
      if (sc) sc.scrollTop = 0
      return {
        initialScrollP,
        afterScrollP,
        headerBackdropFilter: headerStyle ? headerStyle.backdropFilter : 'missing',
        ambientDisplay: ambStyle ? ambStyle.display : 'missing',
        ambientOpacity: ambStyle ? ambStyle.opacity : 'missing',
      }
    })
    report.glassAudit.desktop = scrollAudit

    // Measure scroll frame timings
    report.frameMetrics.push(
      await measureFrameTimings(page, 'desktop-scroll', async () => {
        await page.evaluate(() => {
          const sc = document.querySelector('.gl-scroll-stage')
          if (!sc) return
          sc.scrollTop = 260
          setTimeout(() => { sc.scrollTop = 0 }, 200)
        })
      }),
    )

    // 3. Test Dialog & Ctrl+K Command Palette
    await page.keyboard.press('Control+k')
    await page.waitForTimeout(350)
    const dialogBackdrop = await page.evaluate(() => {
      const el = document.querySelector('.gl-dialog-panel')
      return el ? getComputedStyle(el).backdropFilter : 'missing'
    })
    report.glassAudit.dialogBackdropFilter = dialogBackdrop
    await page.screenshot({ path: path.join(OUT_DIR, 'cmd-palette-1440.png') })
    await page.keyboard.press('Escape')
    await page.waitForTimeout(250)

    // 4. Open Theme Quick Panel, switch to Dark + Teal
    await page.locator('button[aria-label="主题与玻璃设置"]').click()
    await page.waitForTimeout(350)
    await page.screenshot({ path: path.join(OUT_DIR, 'theme-panel-1440.png') })
    report.frameMetrics.push(
      await measureFrameTimings(page, 'theme-switch-dark-teal', async () => {
        await page.locator('.gl-theme-panel button[role="tab"]:has-text("深色")').click()
        await page.waitForTimeout(120)
        await page.locator('.gl-theme-panel button[aria-label="科技青"]').click()
      }),
    )
    await page.keyboard.press('Escape')
    await page.waitForTimeout(350)
    await page.screenshot({ path: path.join(OUT_DIR, 'today-dark-teal-1440.png') })

    // 5. Switch back to Light + Orange for standard baseline screenshots
    await page.locator('button[aria-label="主题与玻璃设置"]').click()
    await page.waitForTimeout(250)
    await page.locator('.gl-theme-panel button[role="tab"]:has-text("浅色")').click()
    await page.locator('.gl-theme-panel button[aria-label="竞速橙"]').click()
    await page.keyboard.press('Escape')
    await page.waitForTimeout(350)

    // 6. Visit Gilo Coach Page (Light + Dark)
    await page.goto(`${BASE_URL}/coach`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(1000)
    const desktopCoachAudit = await page.evaluate(() => {
      const el = document.querySelector('.gl-composer-glass')
      const head = document.querySelector('.gl-coach-head')
      const scrollHeader = document.querySelector('.gl-scroll-header')
      const msgTurns = document.querySelectorAll('.chat-message').length
      const evidenceDetails = document.querySelectorAll('.evidence-details').length
      const errToasts = Array.from(document.querySelectorAll('.el-message--error')).map((n) => n.textContent?.trim())
      const headRect = head ? head.getBoundingClientRect() : null
      const shRect = scrollHeader ? scrollHeader.getBoundingClientRect() : null
      return {
        composerBackdropFilter: el ? getComputedStyle(el).backdropFilter : 'missing',
        messageCount: msgTurns,
        evidenceCount: evidenceDetails,
        errorToasts: errToasts,
        headerTopNotClipped: headRect && shRect ? headRect.top >= shRect.bottom - 2 : false,
        headerTop: headRect ? Math.round(headRect.top) : null,
        scrollHeaderBottom: shRect ? Math.round(shRect.bottom) : null,
      }
    })
    report.glassAudit.composerBackdropFilter = desktopCoachAudit.composerBackdropFilter
    report.coachAudit.desktop = desktopCoachAudit
    await page.screenshot({ path: path.join(OUT_DIR, 'coach-light-1440.png') })

    // Type draft to verify state preservation across responsive breakpoint change (1440 -> 390)
    const draftText = '测试视口切换不丢失草稿：明天长距离配速怎么控？'
    await page.locator('textarea').first().fill(draftText)

    // Dark mode Gilo
    await page.locator('button[aria-label="切换为深色主题"]').click()
    await page.waitForTimeout(350)
    await page.screenshot({ path: path.join(OUT_DIR, 'coach-dark-1440.png') })

    // Switch viewport to mobile 390x844 WITHOUT reloading -> check draft preservation & MobileTabBar glass
    await page.setViewportSize({ width: 390, height: 844 })
    await page.waitForTimeout(450)
    const preservedDraft = await page.locator('textarea').first().inputValue()
    report.interactions.draftPreservedAcrossResize = preservedDraft === draftText
    const mobileAudit = await page.evaluate(() => {
      const dock = document.querySelector('.gl-mobile-dock')
      const composer = document.querySelector('.gl-composer-glass')
      const ambient = document.querySelector('.gl-ambient')
      const blur = document.querySelector('.gl-bottom-blur')
      const dockRect = dock ? dock.getBoundingClientRect() : null
      const compRect = composer ? composer.getBoundingClientRect() : null
      return {
        dockBackdropFilter: dock ? getComputedStyle(dock).backdropFilter : 'missing',
        ambientDisplay: ambient ? getComputedStyle(ambient).display : 'missing',
        bottomBlurDisplay: blur ? getComputedStyle(blur).display : 'hidden',
        composerAboveDock: compRect && dockRect ? compRect.bottom <= dockRect.top + 1 : false,
        composerBottom: compRect ? Math.round(compRect.bottom) : null,
        dockTop: dockRect ? Math.round(dockRect.top) : null,
      }
    })
    report.glassAudit.mobileCoach = mobileAudit
    report.coachAudit.mobile = {
      composerAboveDock: mobileAudit.composerAboveDock,
      composerBottom: mobileAudit.composerBottom,
      dockTop: mobileAudit.dockTop,
      bottomBlurHiddenOnCoach: mobileAudit.bottomBlurDisplay === 'hidden',
    }
    await page.screenshot({ path: path.join(OUT_DIR, 'coach-dark-390.png') })

    // Switch back to Light and check Today on 390px + 9 widths sweep
    await page.locator('button[aria-label="切换为浅色主题"]').click()
    await page.waitForTimeout(300)
    await page.screenshot({ path: path.join(OUT_DIR, 'coach-light-390.png') })

    report.frameMetrics.push(
      await measureFrameTimings(page, 'mobile-tab-switch', async () => {
        await page.locator('.gl-mobile-dock a:has-text("今日")').click()
        await page.waitForTimeout(260)
      }),
    )
    await page.waitForTimeout(600)
    report.glassAudit.mobileToday = await page.evaluate(() => {
      const dock = document.querySelector('.gl-mobile-dock')
      const ambient = document.querySelector('.gl-ambient')
      const blur = document.querySelector('.gl-bottom-blur')
      return {
        dockBackdropFilter: dock ? getComputedStyle(dock).backdropFilter : 'missing',
        ambientDisplay: ambient ? getComputedStyle(ambient).display : 'missing',
        bottomBlurDisplay: blur ? getComputedStyle(blur).display : 'missing',
      }
    })
    await page.screenshot({ path: path.join(OUT_DIR, 'today-light-390.png') })

    // Check BottomSheet gesture container on 390px
    await page.locator('button[aria-label="主题与玻璃设置"]').click()
    await page.waitForTimeout(350)
    const sheetBackdrop = await page.evaluate(() => {
      const el = document.querySelector('.gl-sheet-box')
      return el ? getComputedStyle(el).backdropFilter : 'missing'
    })
    report.glassAudit.bottomSheetBackdropFilter = sheetBackdrop
    await page.screenshot({ path: path.join(OUT_DIR, 'sheet-light-390.png') })
    await page.locator('.gl-sheet-close').click()
    await page.waitForTimeout(250)

    // Dark mobile Today
    await page.locator('button[aria-label="切换为深色主题"]').click()
    await page.waitForTimeout(350)
    await page.screenshot({ path: path.join(OUT_DIR, 'today-dark-390.png') })
    await page.locator('button[aria-label="切换为浅色主题"]').click()
    await page.waitForTimeout(300)

    // 7. Full 9-width overflow sweep on /today and /coach
    for (const w of WIDTHS) {
      await page.setViewportSize({ width: w, height: w <= 430 ? 844 : 900 })
      await page.waitForTimeout(260)
      const overflowToday = await page.evaluate(() => {
        const doc = document.documentElement
        const stage = document.querySelector('.gl-scroll-stage')
        return {
          docOverflow: doc.scrollWidth - doc.clientWidth,
          stageOverflow: stage ? stage.scrollWidth - stage.clientWidth : 0,
        }
      })
      report.widths.push({ route: '/today', width: w, ...overflowToday })
      if ([320, 430, 768, 1024, 1280, 1920, 2560].includes(w)) {
        await page.screenshot({ path: path.join(OUT_DIR, `today-light-${w}.png`) })
      }
    }

    // Check sidebar collapse toggle at 1440px
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.waitForTimeout(250)
    await page.locator('.gl-sidebar button[aria-label="收起侧栏"]').click()
    await page.waitForTimeout(320)
    report.interactions.sidebarCollapsedWidth = await page.evaluate(() => {
      const el = document.querySelector('.gl-sidebar')
      return el ? getComputedStyle(el).width : 'missing'
    })
    await page.locator('.gl-sidebar button[aria-label="展开侧栏"]').click()
    await page.waitForTimeout(250)

    fs.writeFileSync(path.join(OUT_DIR, 'report.json'), JSON.stringify(report, null, 2))
    console.log(JSON.stringify(report, null, 2))
  } finally {
    await browser.close()
  }
}

run().catch((err) => {
  console.error(err)
  process.exit(1)
})
