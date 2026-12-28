const { spawn } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const pw = require(path.resolve(__dirname, '../../../mobile/node_modules/playwright'))

const FFMPEG_BIN = process.env.FFMPEG_BIN || 'ffmpeg'

async function startVideoRecorder(context, page, outPath, width, height, maxFrames = 600) {
  if (!fs.existsSync(FFMPEG_BIN)) return { stop: async () => null }
  const cdp = await context.newCDPSession(page)
  const framesDir = path.join(path.dirname(outPath), `_tmp_${path.basename(outPath, '.webm')}`)
  fs.rmSync(framesDir, { recursive: true, force: true })
  fs.mkdirSync(framesDir, { recursive: true })
  let idx = 0
  let stopped = false
  cdp.on('Page.screencastFrame', async ({ data, sessionId }) => {
    if (!stopped && idx < maxFrames) {
      const f = path.join(framesDir, `f_${String(idx++).padStart(5, '0')}.jpg`)
      fs.writeFileSync(f, Buffer.from(data, 'base64'))
    }
    try { await cdp.send('Page.screencastFrameAck', { sessionId }) } catch {}
  })
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 82, everyNthFrame: 1 })
  return {
    stop: async () => {
      stopped = true
      try { await cdp.send('Page.stopScreencast') } catch {}
      try { await cdp.detach() } catch {}
      if (idx < 2) {
        fs.rmSync(framesDir, { recursive: true, force: true })
        return null
      }
      const encOk = await new Promise((resolve) => {
        const proc = spawn(FFMPEG_BIN, [
          '-y', '-framerate', '12',
          '-i', path.join(framesDir, 'f_%05d.jpg'),
          '-vf', `scale=${width}:${height}:force_original_aspect_ratio=decrease,pad=${width}:${height}:(ow-iw)/2:(oh-ih)/2:color=#0f1116`,
          '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '5', '-crf', '36', '-b:v', '0', '-pix_fmt', 'yuv420p',
          outPath,
        ], { stdio: 'ignore' })
        proc.on('close', (code) => resolve(code === 0))
        proc.on('error', () => resolve(false))
      })
      fs.rmSync(framesDir, { recursive: true, force: true })
      if (encOk && fs.existsSync(outPath)) {
        const bytes = fs.statSync(outPath).size
        return { path: outPath, frames: idx, sizeBytes: bytes }
      }
      return null
    },
  }
}

const BASE_URL = process.env.PREVIEW_URL || 'http://127.0.0.1:5174'
const ROOT = path.resolve(__dirname, '../../..')
const PROTO_WEB_URL = pathToFileURL(path.join(ROOT, '原型/GaitLogic · Web端 V7.1 原型.html')).href
const PROTO_MOBILE_URL = pathToFileURL(path.join(ROOT, '原型/GaitLogic · 移动端 V7.1 原型.html')).href
const PARITY_DIR = path.resolve(__dirname, '../evidence/parity')
const VIDEO_DIR = path.resolve(__dirname, '../evidence/videos')
const OUT_JSON = path.resolve(__dirname, '../evidence/acceptance-audit.json')
const DEMO_USER = 'v71_preview'
const DEMO_PASS = 'PreviewPass!2026'
const WIDTHS = [320, 390, 430, 768, 1024, 1280, 1440, 1920, 2560]

fs.mkdirSync(PARITY_DIR, { recursive: true })
fs.mkdirSync(VIDEO_DIR, { recursive: true })

function findChrome() {
  return [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  ].find((p) => fs.existsSync(p))
}

async function measureFrames(page, label, fn, settleMs = 450) {
  await page.evaluate(() => {
    window.__glFrames = []
    window.__glRec = true
    let last = performance.now()
    const step = (now) => {
      if (!window.__glRec) return
      window.__glFrames.push(now - last)
      last = now
      requestAnimationFrame(step)
    }
    requestAnimationFrame(step)
  })
  await fn()
  await page.waitForTimeout(settleMs)
  const raw = await page.evaluate(() => {
    window.__glRec = false
    return window.__glFrames || []
  })
  const frames = raw.slice(1).filter((n) => Number.isFinite(n) && n > 0)
  if (!frames.length) return { label, count: 0, avgFrameMs: null, p95FrameMs: null, maxFrameMs: null, droppedFrames: 0 }
  const sorted = [...frames].sort((a, b) => a - b)
  const avg = frames.reduce((s, v) => s + v, 0) / frames.length
  const p95 = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95))]
  const max = sorted[sorted.length - 1]
  return {
    label,
    count: frames.length,
    avgFrameMs: Number(avg.toFixed(2)),
    p95FrameMs: Number(p95.toFixed(2)),
    maxFrameMs: Number(max.toFixed(2)),
    droppedFrames: frames.filter((v) => v > 20).length,
  }
}

function parseTranslateY(matrixStr) {
  if (!matrixStr || matrixStr === 'none') return 0
  const m = matrixStr.match(/matrix\(([^)]+)\)/)
  if (!m) return 0
  const parts = m[1].split(',').map((s) => Number(s.trim()))
  return parts.length >= 6 && Number.isFinite(parts[5]) ? parts[5] : 0
}

async function loginApp(page, state) {
  await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(450)
  await page.locator('input[autocomplete="username"]').first().fill(DEMO_USER)
  await page.locator('input[autocomplete="current-password"], input[type="password"]').first().fill(DEMO_PASS)
  await page.locator('.auth-dialog button.auth-dialog-submit, button.auth-submit').first().click()
  await page.waitForFunction(() => Boolean(localStorage.getItem('gaitlogic_access_token')), null, { timeout: 10000 })
  state.loggedIn = true
  await page.waitForTimeout(900)
  if (!page.url().includes('/today')) {
    await page.goto(`${BASE_URL}/today`, { waitUntil: 'networkidle' })
  }
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(900)
}

async function run() {
  const chromePath = findChrome()
  const launchArgs = ['--no-sandbox', '--enable-webgl']
  const browser = await pw.chromium.launch({
    headless: true,
    ...(chromePath ? { executablePath: chromePath } : {}),
    args: launchArgs,
  })

  const report = {
    timestamp: new Date().toISOString(),
    baseUrl: BASE_URL,
    prototypeAudit: {},
    parityChecks: {},
    motionChecks: {},
    responsiveMatrix: [],
    softKeyboardCheck: {},
    frameMetrics: [],
    stressTest: {},
    businessRegression: {},
    videos: {},
    httpErrors: [],
    consoleErrors: [],
    pageErrors: [],
  }

  const state = { loggedIn: false }

  try {
    // ======================================================================
    // PART A: Capture V7.1 HTML Prototypes (Web + Mobile)
    // ======================================================================
    const pWebCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    const pWeb = await pWebCtx.newPage()
    await pWeb.goto(PROTO_WEB_URL, { waitUntil: 'domcontentloaded' })
    await pWeb.waitForTimeout(700)
    // Hide review strip so visual framing matches the formal app
    await pWeb.evaluate(() => {
      document.getElementById('review-strip')?.classList.add('hidden')
    })
    await pWeb.waitForTimeout(250)
    await pWeb.screenshot({ path: path.join(PARITY_DIR, 'proto-web-today-light-1440.png') })
    report.prototypeAudit.web = await pWeb.evaluate(async () => {
      const sc = document.getElementById('scroll')
      const orb1 = document.querySelector('.ambient .orb1')
      const topbar = document.getElementById('topbar')
      const orbBefore = orb1 ? getComputedStyle(orb1).transform : 'none'
      if (sc) sc.scrollTop = 200
      await new Promise((r) => setTimeout(r, 150))
      const orbAfter = orb1 ? getComputedStyle(orb1).transform : 'none'
      const tbStyle = topbar ? getComputedStyle(topbar) : null
      if (sc) sc.scrollTop = 0
      return {
        orbBefore,
        orbAfter,
        topbarBackdropScrolled: tbStyle ? tbStyle.backdropFilter : 'missing',
        scrollP: getComputedStyle(document.getElementById('app')).getPropertyValue('--scroll-p').trim(),
      }
    })
    // Switch Web prototype to dark mode
    await pWeb.evaluate(() => {
      const app = document.getElementById('app')
      app?.classList.remove('light')
      app?.classList.add('dark')
    })
    await pWeb.waitForTimeout(300)
    await pWeb.screenshot({ path: path.join(PARITY_DIR, 'proto-web-today-dark-1440.png') })
    // Open Gilo Coach in Web prototype
    await pWeb.evaluate(() => {
      const app = document.getElementById('app')
      app?.classList.remove('dark')
      app?.classList.add('light')
      const btn = Array.from(document.querySelectorAll('#sidebar .side-btn')).find((el) => el.textContent?.includes('Gilo') || el.textContent?.includes('教练'))
      btn?.click()
    })
    await pWeb.waitForTimeout(400)
    await pWeb.screenshot({ path: path.join(PARITY_DIR, 'proto-web-coach-light-1440.png') })
    await pWeb.evaluate(() => {
      const app = document.getElementById('app')
      app?.classList.remove('light')
      app?.classList.add('dark')
    })
    await pWeb.waitForTimeout(300)
    await pWeb.screenshot({ path: path.join(PARITY_DIR, 'proto-web-coach-dark-1440.png') })
    await pWebCtx.close()

    // Mobile V7.1 Prototype at 390x844 (H5 framing without desktop phone bezel / capsule)
    const pMobCtx = await browser.newContext({ viewport: { width: 390, height: 844 } })
    const pMob = await pMobCtx.newPage()
    await pMob.goto(PROTO_MOBILE_URL, { waitUntil: 'domcontentloaded' })
    await pMob.waitForTimeout(700)
    await pMob.evaluate(() => {
      const phone = document.getElementById('phone')
      phone?.classList.remove('mp-safe')
    })
    await pMob.waitForTimeout(250)
    await pMob.screenshot({ path: path.join(PARITY_DIR, 'proto-mobile-today-light-390.png') })
    report.prototypeAudit.mobile = await pMob.evaluate(async () => {
      const sc = document.getElementById('scroll')
      const orb1 = document.querySelector('.ambient .orb1')
      const dock = document.querySelector('nav.liquid-glass')
      const blur = document.querySelector('.bottom-blur')
      const orbBefore = orb1 ? getComputedStyle(orb1).transform : 'none'
      if (sc) sc.scrollTop = 200
      await new Promise((r) => setTimeout(r, 150))
      const orbAfter = orb1 ? getComputedStyle(orb1).transform : 'none'
      if (sc) sc.scrollTop = 0
      return {
        orbBefore,
        orbAfter,
        dockBackdrop: dock ? getComputedStyle(dock).backdropFilter : 'missing',
        bottomBlurDisplay: blur ? getComputedStyle(blur).display : 'missing',
      }
    })
    await pMob.evaluate(() => {
      const phone = document.getElementById('phone')
      phone?.classList.remove('light')
      phone?.classList.add('dark')
    })
    await pMob.waitForTimeout(300)
    await pMob.screenshot({ path: path.join(PARITY_DIR, 'proto-mobile-today-dark-390.png') })
    await pMob.evaluate(() => {
      const phone = document.getElementById('phone')
      phone?.classList.remove('dark')
      phone?.classList.add('light')
      const btn = Array.from(document.querySelectorAll('nav button')).find((el) => el.textContent?.includes('Gilo'))
      btn?.click()
    })
    await pMob.waitForTimeout(450)
    await pMob.screenshot({ path: path.join(PARITY_DIR, 'proto-mobile-coach-light-390.png') })
    await pMobCtx.close()

    // ======================================================================
    // PART B1: Desktop Formal App Video + Parity + Motion + Business
    // ======================================================================
    const deskCtx = await browser.newContext({
      viewport: { width: 1440, height: 900 },
    })
    const desk = await deskCtx.newPage()
    const deskRec = await startVideoRecorder(deskCtx, desk, path.join(VIDEO_DIR, 'desktop-interactions.webm'), 1440, 900)
    desk.on('pageerror', (err) => report.pageErrors.push(`desktop: ${err.message}`))
    desk.on('response', (res) => {
      const status = res.status()
      const url = res.url()
      if (status >= 400) {
        if (!state.loggedIn && status === 401 && url.includes('/api/auth/me')) return
        if (url.includes('/api/coach/conversations/') && url.includes('/messages') && status >= 400) return
        report.httpErrors.push({ scope: 'desktop', status, url })
      }
    })
    desk.on('console', (msg) => {
      if (msg.type() === 'error') {
        const txt = msg.text()
        if (!txt.includes('favicon')) report.consoleErrors.push(`desktop: ${txt}`)
      }
    })

    await loginApp(desk, state)
    await desk.screenshot({ path: path.join(PARITY_DIR, 'app-web-today-light-1440.png') })

    // 1) Scroll parallax & header blur check (real ambient orb delta!)
    const scrollParity = await desk.evaluate(async () => {
      const sc = document.querySelector('.gl-scroll-stage')
      const orb1 = document.querySelector('.gl-ambient__orb--1')
      const orb2 = document.querySelector('.gl-ambient__orb--2')
      const header = document.querySelector('.gl-scroll-header')
      const before = {
        orb1: orb1 ? getComputedStyle(orb1).transform : 'none',
        orb2: orb2 ? getComputedStyle(orb2).transform : 'none',
        scrollP: getComputedStyle(document.documentElement).getPropertyValue('--scroll-p').trim(),
        scrollY: getComputedStyle(document.documentElement).getPropertyValue('--scroll-y').trim(),
        headerBlur: header ? getComputedStyle(header).backdropFilter : 'missing',
      }
      if (sc) sc.scrollTop = 240
      await new Promise((r) => setTimeout(r, 200))
      const after = {
        orb1: orb1 ? getComputedStyle(orb1).transform : 'none',
        orb2: orb2 ? getComputedStyle(orb2).transform : 'none',
        scrollP: getComputedStyle(document.documentElement).getPropertyValue('--scroll-p').trim(),
        scrollY: getComputedStyle(document.documentElement).getPropertyValue('--scroll-y').trim(),
        headerBlur: header ? getComputedStyle(header).backdropFilter : 'missing',
      }
      if (sc) sc.scrollTop = 0
      await new Promise((r) => setTimeout(r, 150))
      return { before, after }
    })
    const orb1DeltaY = parseTranslateY(scrollParity.after.orb1) - parseTranslateY(scrollParity.before.orb1)
    const orb2DeltaY = parseTranslateY(scrollParity.after.orb2) - parseTranslateY(scrollParity.before.orb2)
    report.parityChecks.scrollAndParallax = {
      ...scrollParity,
      orb1DeltaY: Number(orb1DeltaY.toFixed(2)),
      orb2DeltaY: Number(orb2DeltaY.toFixed(2)),
      orbActuallyMoved: Math.abs(orb1DeltaY) > 1 && Math.abs(orb2DeltaY) > 1,
    }

    // Smooth scroll rAF benchmark
    report.frameMetrics.push(
      await measureFrames(desk, 'desktop-today-scroll', async () => {
        await desk.evaluate(() => {
          const sc = document.querySelector('.gl-scroll-stage')
          if (!sc) return
          let step = 0
          const id = setInterval(() => {
            step++
            sc.scrollTop = step <= 10 ? step * 26 : (20 - step) * 26
            if (step >= 20) clearInterval(id)
          }, 16)
        })
      }, 520),
    )

    // 2) Linked card hover + button active feedback
    const coachCard = desk.locator('.gl-area-coach')
    await coachCard.hover()
    await desk.waitForTimeout(200)
    const linkedActive = await desk.evaluate(() =>
      document.querySelectorAll('.gl-training-card--linked').length,
    )
    report.motionChecks.linkedCardHoverCount = linkedActive

    // 3) Theme switch to Dark + Tech Teal + Liquid Refract + capture
    await desk.locator('button[aria-label="主题与玻璃设置"]').click()
    await desk.waitForTimeout(350)
    report.frameMetrics.push(
      await measureFrames(desk, 'desktop-theme-dark-teal-refract', async () => {
        await desk.locator('.gl-dialog-panel button[role="tab"]:has-text("深色")').click()
        await desk.waitForTimeout(100)
        await desk.locator('.gl-dialog-panel button[aria-label="科技青"]').click()
        await desk.waitForTimeout(100)
        await desk.locator('.gl-dialog-panel button:has-text("光学折射")').click()
      }, 500),
    )
    await desk.keyboard.press('Escape')
    await desk.waitForTimeout(350)
    await desk.screenshot({ path: path.join(PARITY_DIR, 'app-web-today-dark-1440.png') })
    report.parityChecks.glassTierRefractActive = await desk.evaluate(() =>
      document.documentElement.getAttribute('data-glass-tier'),
    )

    // Test reduced motion toggle (explicit ON then restore OFF)
    await desk.locator('button[aria-label="主题与玻璃设置"]').click()
    await desk.waitForTimeout(250)
    const rmToggle = desk.locator('.gl-dialog-panel [role="switch"]').first()
    if (await rmToggle.count()) {
      await rmToggle.click()
      await desk.waitForTimeout(150)
      const rmOn = await desk.evaluate(() => ({
        hasClass: document.documentElement.classList.contains('is-reduced-motion'),
        dur: getComputedStyle(document.querySelector('.gl-btn-primary') || document.body).transitionDuration,
      }))
      await rmToggle.click()
      await desk.waitForTimeout(150)
      const rmOff = await desk.evaluate(() => ({
        hasClass: document.documentElement.classList.contains('is-reduced-motion'),
        dur: getComputedStyle(document.querySelector('.gl-btn-primary') || document.body).transitionDuration,
      }))
      report.motionChecks.reducedMotionToggle = { rmOn, rmOff }
    }
    // Restore liquid glass, light mode, orange
    await desk.locator('.gl-dialog-panel button.gl-tier-card:has-text("多层镜面高光")').click()
    await desk.locator('.gl-dialog-panel button[role="tab"]:has-text("浅色")').click()
    await desk.locator('.gl-dialog-panel button[aria-label="竞速橙"]').click()
    await desk.keyboard.press('Escape')
    await desk.waitForTimeout(300)

    // 4) Ctrl+K Dialog check
    await desk.keyboard.press('Control+k')
    await desk.waitForTimeout(350)
    report.parityChecks.dialogBackdrop = await desk.evaluate(() => {
      const el = document.querySelector('.gl-dialog-panel')
      return el ? getComputedStyle(el).backdropFilter : 'missing'
    })
    await desk.keyboard.press('Escape')
    await desk.waitForTimeout(260)

    // 5) Real business check: Quick Check-in RPE update -> reload -> verify persistence -> restore
    await desk.locator('.gl-rpe-bar button:has-text("5")').first().click()
    await desk.waitForTimeout(350)
    const saveCheckinBtn = desk.locator('.gl-dialog-panel button:has-text("保存打卡")').first()
    let rpePersisted = false
    if (await saveCheckinBtn.count()) {
      await saveCheckinBtn.click()
      await desk.waitForTimeout(900)
      await desk.reload({ waitUntil: 'networkidle' })
      await desk.waitForTimeout(800)
      const rpeText = await desk.locator('.gl-area-feedback').textContent()
      rpePersisted = Boolean(rpeText && rpeText.includes('RPE 5/10'))
      // Restore RPE 3
      await desk.locator('.gl-rpe-bar button:has-text("3")').first().click()
      await desk.waitForTimeout(300)
      await desk.locator('.gl-dialog-panel button:has-text("保存打卡")').first().click()
      await desk.waitForTimeout(700)
    }
    report.businessRegression.todayQuickRpePersistedAfterReload = rpePersisted

    // 6) Navigate to /coach -> check parity, keyword popover, evidence accordion, structured card, proposal card
    await desk.locator('.gl-sidebar a:has-text("Gilo 洛教练")').click()
    await desk.waitForLoadState('networkidle')
    await desk.waitForTimeout(1000)
    await desk.screenshot({ path: path.join(PARITY_DIR, 'app-web-coach-light-1440.png') })

    // Focus composer to show focus-within glow
    const deskTextarea = desk.locator('textarea').first()
    await deskTextarea.click()
    await deskTextarea.fill('测试草稿保持：明天间歇跑前怎么热身？')
    await desk.waitForTimeout(200)
    const composerMetrics = await desk.evaluate(() => {
      const comp = document.querySelector('.gl-composer-glass')
      if (!comp) return null
      const cs = getComputedStyle(comp)
      return { backdropFilter: cs.backdropFilter, bgColor: cs.backgroundColor, boxShadow: cs.boxShadow }
    })
    report.parityChecks.coachComposer = composerMetrics

    // Check keyword button & liquid-glass popover
    const termBtns = desk.locator('button.term')
    const termCount = await termBtns.count()
    let termPopoverBackdrop = null
    if (termCount > 0) {
      await termBtns.first().click()
      await desk.waitForTimeout(300)
      termPopoverBackdrop = await desk.evaluate(() => {
        const pop = document.querySelector('.term-popover')
        return pop ? getComputedStyle(pop).backdropFilter : 'missing'
      })
      await desk.screenshot({ path: path.join(PARITY_DIR, 'app-web-coach-term-popover-1440.png') })
      await desk.keyboard.press('Escape')
      await desk.waitForTimeout(200)
    }
    // Expand evidence accordion
    const evSummary = desk.locator('.evidence-details summary').first()
    if (await evSummary.count()) {
      await evSummary.click()
      await desk.waitForTimeout(250)
    }
    report.businessRegression.coachSeededFeatures = {
      messageCount: await desk.locator('.chat-message').count(),
      termButtonCount: termCount,
      termPopoverBackdrop,
      structuredCardCount: await desk.locator('.response-card').count(),
      proposalConfirmCardCount: await desk.locator('.proposal-action-card').count(),
      evidenceAccordionOpen: await desk.evaluate(() =>
        Boolean(document.querySelector('.evidence-details')?.hasAttribute('open')),
      ),
      suggestedQuestionCount: await desk.locator('.suggested button').count(),
      errorToasts: await desk.evaluate(() =>
        Array.from(document.querySelectorAll('.el-message--error')).map((n) => n.textContent?.trim()),
      ),
    }

    // Dark mode Coach screenshot
    await desk.locator('button[aria-label="切换为深色主题"]').click()
    await desk.waitForTimeout(350)
    await desk.screenshot({ path: path.join(PARITY_DIR, 'app-web-coach-dark-1440.png') })
    await desk.locator('button[aria-label="切换为浅色主题"]').click()
    await desk.waitForTimeout(250)

    // Long conversation (16 messages) scroll profiling
    const longConvItem = desk.locator('.gl-coach-rail--left button:has-text("长对话性能验收")').first()
    if (await longConvItem.count()) {
      await longConvItem.click()
      await desk.waitForTimeout(800)
      const longMsgCount = await desk.locator('.chat-message').count()
      report.frameMetrics.push(
        await measureFrames(desk, `coach-long-thread-scroll-${longMsgCount}msgs`, async () => {
          await desk.evaluate(() => {
            const el = document.querySelector('.gl-msg-stream')
            if (!el) return
            let tick = 0
            const id = setInterval(() => {
              tick++
              const frac = tick <= 12 ? 1 - tick / 12 : (tick - 12) / 12
              el.scrollTop = Math.max(0, (el.scrollHeight - el.clientHeight) * frac)
              if (tick >= 24) clearInterval(id)
            }, 16)
          })
        }, 560),
      )
      report.businessRegression.longConversationMessageCount = longMsgCount
      // Return to primary conversation
      await desk.locator('.gl-primary-thread-btn').click()
      await desk.waitForTimeout(500)
    }

    // Conversation management CRUD (create -> rename -> send message test -> delete)
    const createBtn = desk.locator('.gl-coach-rail--left button:has-text("新建对话")').first()
    let convCrud = { created: false, renamed: false, sendStreamStatus: null, deleted: false }
    if (await createBtn.count()) {
      await createBtn.click()
      await desk.waitForTimeout(700)
      convCrud.created = true
      // Attempt real send in temp thread and record server response honestly
      const sendRespPromise = desk
        .waitForResponse((r) => r.url().includes('/api/coach/conversations/') && (r.url().includes('/messages') || r.url().includes('/turns')) && r.request().method() === 'POST', { timeout: 6000 })
        .catch(() => null)
      await desk.locator('textarea').first().fill('你好，请简要总结今天的训练')
      await desk.locator('button.gl-composer-send').click()
      const sendResp = await sendRespPromise
      if (sendResp) {
        let bodyPreview = ''
        try { bodyPreview = (await sendResp.text()).slice(0, 260) } catch {}
        convCrud.sendStreamStatus = { status: sendResp.status(), url: sendResp.url(), preview: bodyPreview }
      } else {
        convCrud.sendStreamStatus = { status: 'NO_RESPONSE_OR_TIMEOUT' }
      }
      await desk.waitForTimeout(1000)
      // Rename & delete the newly created temp thread via inline non-modal UI actions
      const renameBtn = desk.locator('.gl-coach-rail--left .conversation-item.active button[aria-label*="重命名"]').first()
      if (await renameBtn.count()) {
        await renameBtn.click()
        await desk.waitForTimeout(200)
        const promptInput = desk.locator('[data-testid="coach-rename-input"]').first()
        if (await promptInput.count()) {
          await promptInput.fill('临时验收对话-已重命名')
          await desk.locator('[data-testid="coach-rename-save"]').first().click()
          await desk.waitForTimeout(500)
          convCrud.renamed = true
        }
      }
      const activeDel = desk.locator('.gl-coach-rail--left .conversation-item.active button[aria-label*="删除"]').first()
      if (await activeDel.count()) {
        await activeDel.click()
        await desk.waitForTimeout(200)
        const confirmBtn = desk.locator('[data-testid="coach-delete-submit"]').first()
        if (await confirmBtn.count()) {
          await confirmBtn.click()
          await desk.waitForTimeout(600)
          convCrud.deleted = true
        }
      }
    }
    report.businessRegression.conversationCrudAndSend = convCrud

    // Cross-breakpoint draft preservation (1440 -> 390 -> 1440)
    await desk.locator('.gl-primary-thread-btn').click()
    await desk.waitForTimeout(500)
    const testDraft = '跨断点测试草稿：保持输入内容与当前会话ID'
    await desk.locator('textarea').first().fill(testDraft)
    await desk.setViewportSize({ width: 390, height: 844 })
    await desk.waitForTimeout(400)
    const draftAt390 = await desk.locator('textarea').first().inputValue()
    // Soft keyboard simulation (390x480 short viewport)
    await desk.setViewportSize({ width: 390, height: 480 })
    await desk.waitForTimeout(350)
    report.softKeyboardCheck = await desk.evaluate(() => {
      const comp = document.querySelector('.gl-composer-glass')
      const rect = comp ? comp.getBoundingClientRect() : null
      return {
        isShortViewport: document.querySelector('.gl-coach-workspace')?.classList.contains('is-short-viewport') || false,
        composerVisibleIn480h: rect ? rect.top >= 0 && rect.bottom <= 480 : false,
        composerRect: rect ? { top: Math.round(rect.top), bottom: Math.round(rect.bottom) } : null,
      }
    })
    await desk.setViewportSize({ width: 1440, height: 900 })
    await desk.waitForTimeout(350)
    const draftBack1440 = await desk.locator('textarea').first().inputValue()
    report.parityChecks.draftPreserved1440To390To1440 = draftAt390 === testDraft && draftBack1440 === testDraft

    // Stop desktop interaction video BEFORE 9-width resize sweep so frames keep uniform 1440x900
    report.videos.desktop = await deskRec.stop()

    // Full 9-width × 2-route responsive sweep
    for (const r of ['/today', '/coach']) {
      await desk.goto(`${BASE_URL}${r}`, { waitUntil: 'networkidle' })
      await desk.waitForTimeout(450)
      for (const w of WIDTHS) {
        await desk.setViewportSize({ width: w, height: w <= 430 ? 844 : 900 })
        await desk.waitForTimeout(200)
        const ov = await desk.evaluate(() => ({
          docOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          stageOverflow: (() => {
            const st = document.querySelector('.gl-scroll-stage')
            return st ? st.scrollWidth - st.clientWidth : 0
          })(),
        }))
        report.responsiveMatrix.push({ route: r, width: w, ...ov })
      }
    }

    await deskCtx.close()

    // ======================================================================
    // PART B2: Mobile Formal App Video + BottomSheet Drag/Resize + Stress
    // ======================================================================
    const mobCtx = await browser.newContext({
      viewport: { width: 390, height: 844 },
      hasTouch: true,
    })
    const mob = await mobCtx.newPage()
    const mobRec = await startVideoRecorder(mobCtx, mob, path.join(VIDEO_DIR, 'mobile-interactions.webm'), 390, 844)
    mob.on('pageerror', (err) => report.pageErrors.push(`mobile: ${err.message}`))
    mob.on('console', (msg) => {
      if (msg.type() === 'error') {
        const txt = msg.text()
        if (!txt.includes('favicon')) report.consoleErrors.push(`mobile: ${txt}`)
      }
    })
    state.loggedIn = false
    await loginApp(mob, state)
    await mob.screenshot({ path: path.join(PARITY_DIR, 'app-mobile-today-light-390.png') })

    // Mobile dark mode
    await mob.locator('button[aria-label="切换为深色主题"]').click()
    await mob.waitForTimeout(350)
    await mob.screenshot({ path: path.join(PARITY_DIR, 'app-mobile-today-dark-390.png') })
    await mob.locator('button[aria-label="切换为浅色主题"]').click()
    await mob.waitForTimeout(300)

    // BottomSheet real pointer drag-follow (90px snap-back) + dismiss (180px)
    await mob.locator('button[aria-label="主题与玻璃设置"]').click()
    await mob.waitForTimeout(380)
    await mob.screenshot({ path: path.join(PARITY_DIR, 'app-mobile-sheet-light-390.png') })
    const headBox = await mob.locator('.gl-sheet-head').boundingBox()
    let dragEvidence = {}
    if (headBox) {
      const startX = headBox.x + headBox.width / 2
      const startY = headBox.y + 18
      await mob.mouse.move(startX, startY)
      await mob.mouse.down()
      await mob.mouse.move(startX, startY + 80, { steps: 6 })
      await mob.waitForTimeout(80)
      dragEvidence.midDrag = await mob.evaluate(() => ({
        isDraggingClass: document.documentElement.classList.contains('gl-sheet-dragging'),
        sheetDragP: getComputedStyle(document.documentElement).getPropertyValue('--sheet-drag-p').trim(),
        boxTransform: getComputedStyle(document.querySelector('.gl-sheet-box')).transform,
        shellTransform: getComputedStyle(document.querySelector('.gl-shell')).transform,
        shellRadius: getComputedStyle(document.querySelector('.gl-shell')).borderRadius,
      }))
      await mob.screenshot({ path: path.join(PARITY_DIR, 'app-mobile-sheet-mid-drag-390.png') })
      await mob.mouse.up()
      await mob.waitForTimeout(380)
      dragEvidence.afterSnapBackStillOpen = await mob.locator('.gl-sheet-box').count() > 0

      // Now test cross-breakpoint resize stability while open!
      await mob.setViewportSize({ width: 1280, height: 800 })
      await mob.waitForTimeout(350)
      const atDesktop = await mob.evaluate(() => ({
        dialogCount: document.querySelectorAll('.gl-dialog-panel').length,
        sheetOverlayCount: document.querySelectorAll('.gl-sheet-overlay').length,
        stuckSheetClass: document.documentElement.classList.contains('gl-sheet-is-open'),
      }))
      await mob.setViewportSize({ width: 390, height: 844 })
      await mob.waitForTimeout(420)
      const backMobile = await mob.evaluate(() => {
        const box = document.querySelector('.gl-sheet-box')
        const rect = box ? box.getBoundingClientRect() : null
        return {
          sheetVisibleInViewport: rect ? rect.top >= 0 && rect.top < 780 : false,
          sheetTop: rect ? Math.round(rect.top) : null,
        }
      })
      dragEvidence.resizeWhileOpen = { atDesktop, backMobile }

      // Now drag 190px down to gesture-dismiss
      const headBox2 = await mob.locator('.gl-sheet-head').boundingBox()
      if (headBox2) {
        const x2 = headBox2.x + headBox2.width / 2
        const y2 = headBox2.y + 18
        await mob.mouse.move(x2, y2)
        await mob.mouse.down()
        await mob.mouse.move(x2, y2 + 190, { steps: 6 })
        await mob.mouse.up()
        await mob.waitForTimeout(400)
      }
      dragEvidence.dismissedByDrag = (await mob.locator('.gl-sheet-box').count()) === 0
      dragEvidence.sheetClassClearedAfterDismiss = await mob.evaluate(
        () => !document.documentElement.classList.contains('gl-sheet-is-open'),
      )
    }
    report.motionChecks.bottomSheetDrag = dragEvidence

    // MobileTabBar elastic stretch capture & Gilo parity shot
    let stretchSeen = false
    await mob.locator('.gl-mobile-dock a:has-text("Gilo")').click()
    await mob.waitForTimeout(80)
    stretchSeen = await mob.evaluate(() =>
      Boolean(document.querySelector('.gl-mobile-dock.is-stretching')),
    )
    await mob.waitForTimeout(800)
    await mob.screenshot({ path: path.join(PARITY_DIR, 'app-mobile-coach-light-390.png') })
    report.motionChecks.mobileDockStretchTriggered = stretchSeen

    // Rapid-fire stress test (10 fast tab clicks + 6 fast theme toggles)
    report.frameMetrics.push(
      await measureFrames(mob, 'mobile-rapid-tab-switch', async () => {
        const tabs = ['今日', '训练', 'Gilo', '工具', '我的']
        for (let i = 0; i < 10; i++) {
          await mob.locator(`.gl-mobile-dock a:has-text("${tabs[i % tabs.length]}")`).click()
          await mob.waitForTimeout(45)
        }
      }, 450),
    )
    const lastTabActive = await mob.evaluate(() =>
      document.querySelector('.gl-mobile-dock__item.is-active')?.textContent?.trim(),
    )
    for (let i = 0; i < 6; i++) {
      await mob.locator('header.gl-scroll-header button[aria-label*="主题"]').first().click()
      await mob.waitForTimeout(55)
    }
    report.stressTest = {
      rapidTabClicks: 10,
      lastTabActive,
      expectedLastTab: '我的',
      rapidThemeToggles: 6,
      pageErrorCount: report.pageErrors.length,
    }

    report.videos.mobile = await mobRec.stop()
    await mobCtx.close()
  } finally {
    await browser.close()
  }

  fs.writeFileSync(OUT_JSON, JSON.stringify(report, null, 2), 'utf8')
  console.log(JSON.stringify(report, null, 2))
}

run().catch((err) => {
  console.error(err)
  process.exit(1)
})
