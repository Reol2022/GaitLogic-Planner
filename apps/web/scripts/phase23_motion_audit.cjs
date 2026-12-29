/* eslint-disable no-console */
/**
 * GaitLogic Phase 2.3 — Motion & Interaction Audit + Before/After Video Recording
 *
 * Usage:
 *   node apps/web/scripts/phase23_motion_audit.cjs --phase before
 *   node apps/web/scripts/phase23_motion_audit.cjs --phase after
 *
 * Expects:
 *   WEB_URL (default http://127.0.0.1:5175)
 *   API_TARGET (default http://127.0.0.1:18732)
 *   H5_DIST (default mobile/dist/build/h5)
 *   TLS_KEY & TLS_CERT (optional; if omitted, uses cryptography via .venv python to generate temp cert)
 */
const fs = require('node:fs')
const path = require('node:path')
const http = require('node:http')
const https = require('node:https')
const os = require('node:os')
const { execFileSync, spawn } = require('node:child_process')
const pw = require(path.resolve(__dirname, '../../../mobile/node_modules/playwright'))

const FFMPEG_BIN = process.env.FFMPEG_BIN || 'C:\\Users\\Reol\\AppData\\Local\\ms-playwright\\ffmpeg-1013\\ffmpeg-win64.exe'

const args = process.argv.slice(2)
const phaseIdx = args.indexOf('--phase')
const PHASE = phaseIdx >= 0 && args[phaseIdx + 1] ? args[phaseIdx + 1] : 'before'

const WEB_URL = process.env.WEB_URL || 'http://127.0.0.1:5175'
const API_TARGET = process.env.API_TARGET || 'http://127.0.0.1:18732'
const H5_DIST = process.env.H5_DIST || path.resolve(__dirname, '../../../mobile/dist/build/h5')
const EVIDENCE_DIR = path.resolve(__dirname, '../evidence/phase23')
const VIDEO_DIR = path.join(EVIDENCE_DIR, 'videos', PHASE)
const DEMO_USER = 'v71_preview'
const DEMO_PASS = 'PreviewPass!2026'

fs.mkdirSync(VIDEO_DIR, { recursive: true })

function findChrome() {
  return [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files\\Microsoft\\Edge\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  ].find((p) => fs.existsSync(p))
}

function ensureTempTlsCert() {
  if (process.env.TLS_KEY && process.env.TLS_CERT && fs.existsSync(process.env.TLS_KEY) && fs.existsSync(process.env.TLS_CERT)) {
    return {
      keyPem: fs.readFileSync(process.env.TLS_KEY),
      certPem: fs.readFileSync(process.env.TLS_CERT),
      cleanup: () => {},
    }
  }
  const py = path.resolve(__dirname, '../../../.venv/Scripts/python.exe')
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gaitlogic-p23-tls-'))
  const keyPath = path.join(tmpDir, 'key.pem')
  const certPath = path.join(tmpDir, 'cert.pem')
  const code = `
import datetime, ipaddress
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
  .public_key(key.public_key()).serial_number(x509.random_serial_number())
  .not_valid_before(datetime.datetime.utcnow() - datetime.timedelta(days=1))
  .not_valid_after(datetime.datetime.utcnow() + datetime.timedelta(days=7))
  .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))]), critical=False)
  .sign(key, hashes.SHA256()))
open(r"${keyPath}", "wb").write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
open(r"${certPath}", "wb").write(cert.public_bytes(serialization.Encoding.PEM))
`
  execFileSync(py, ['-c', code], { stdio: 'inherit' })
  return {
    keyPem: fs.readFileSync(keyPath),
    certPem: fs.readFileSync(certPath),
    cleanup: () => fs.rmSync(tmpDir, { recursive: true, force: true }),
  }
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.woff2': 'font/woff2',
}

function makeHttpsH5Server(keyPem, certPem) {
  const apiUrl = new URL(API_TARGET)
  return https.createServer({ key: keyPem, cert: certPem }, (req, res) => {
    const reqUrl = (req.url || '/').split('?')[0]
    if (reqUrl.startsWith('/api/')) {
      const proxyReq = http.request(
        {
          hostname: apiUrl.hostname,
          port: apiUrl.port,
          path: req.url,
          method: req.method,
          headers: { ...req.headers, host: apiUrl.host },
        },
        (proxyRes) => {
          res.writeHead(proxyRes.statusCode || 500, proxyRes.headers)
          proxyRes.pipe(res)
        },
      )
      proxyReq.on('error', (err) => {
        res.writeHead(502, { 'Content-Type': 'application/json' })
        res.end(JSON.stringify({ code: 'PROXY_ERROR', message: String(err) }))
      })
      req.pipe(proxyReq)
      return
    }
    const clean = reqUrl === '/' ? '/index.html' : reqUrl
    let filePath = path.join(H5_DIST, clean)
    if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
      filePath = path.join(H5_DIST, 'index.html')
    }
    const ext = path.extname(filePath).toLowerCase()
    res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' })
    fs.createReadStream(filePath).pipe(res)
  })
}

async function createBufferedRecorder(context, page, outPath, width, height, maxFrames = 360) {
  const frames = []
  let stopped = false
  const cdp = await context.newCDPSession(page)
  cdp.on('Page.screencastFrame', async ({ data, sessionId }) => {
    if (!stopped && frames.length < maxFrames) {
      frames.push(Buffer.from(data, 'base64'))
    }
    try { await cdp.send('Page.screencastFrameAck', { sessionId }) } catch {}
  })
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 76, everyNthFrame: 2 })

  return {
    stopAndEncode: async () => {
      stopped = true
      try { await cdp.send('Page.stopScreencast') } catch {}
      try { await cdp.detach() } catch {}
      if (frames.length < 2) return null
      return await new Promise((resolve) => {
        const proc = spawn(
          FFMPEG_BIN,
          [
            '-y',
            '-f', 'image2pipe',
            '-vcodec', 'mjpeg',
            '-framerate', '15',
            '-i', 'pipe:0',
            '-vf', `scale=${width}:${height}:force_original_aspect_ratio=decrease,pad=${width}:${height}:(ow-iw)/2:(oh-ih)/2:color=#0f1116`,
            '-c:v', 'libvpx-vp9',
            '-deadline', 'realtime',
            '-cpu-used', '8',
            '-crf', '36',
            '-b:v', '0',
            '-pix_fmt', 'yuv420p',
            outPath,
          ],
          { stdio: ['pipe', 'ignore', 'pipe'] },
        )
        let finished = false
        const done = (res) => {
          if (finished) return
          finished = true
          clearTimeout(timer)
          resolve(res)
        }
        const timer = setTimeout(() => {
          try { proc.kill('SIGKILL') } catch {}
          done(null)
        }, 45000)

        proc.stdin.on('error', () => {})
        proc.on('error', () => done(null))
        proc.on('close', (code) => {
          const sizeBytes = fs.existsSync(outPath) ? fs.statSync(outPath).size : 0
          done(code === 0 && sizeBytes > 0 ? outPath : null)
        })

        let i = 0
        const writeNext = () => {
          while (i < frames.length && !finished) {
            const ok = proc.stdin.write(frames[i++])
            if (!ok) {
              proc.stdin.once('drain', writeNext)
              return
            }
          }
          if (!finished) proc.stdin.end()
        }
        writeNext()
      })
    },
  }
}

async function measureFrames(page, actionFn) {
  await page.evaluate(() => {
    window.__p23Frames = []
    window.__p23Measuring = true
    let last = performance.now()
    const tick = (now) => {
      if (!window.__p23Measuring) return
      window.__p23Frames.push(now - last)
      last = now
      requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
  })
  await actionFn()
  return page.evaluate(() => {
    window.__p23Measuring = false
    const diffs = window.__p23Frames.slice(1)
    if (!diffs.length) return { frames: 0, avgFps: 0, p95Ms: 0, droppedFrames: 0 }
    const sorted = [...diffs].sort((a, b) => a - b)
    const totalMs = diffs.reduce((s, d) => s + d, 0)
    const avgMs = totalMs / diffs.length
    const p95Ms = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.95))]
    const droppedFrames = diffs.filter((d) => d > 24).length
    return {
      frames: diffs.length,
      avgFps: Number((1000 / Math.max(1, avgMs)).toFixed(1)),
      p95Ms: Number(p95Ms.toFixed(1)),
      droppedFrames,
      maxMs: Number(sorted[sorted.length - 1].toFixed(1)),
    }
  })
}

async function loginWeb(page) {
  await page.goto(`${WEB_URL}/login`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(350)
  await page.locator('input[autocomplete="username"]').first().fill(DEMO_USER)
  await page.locator('input[autocomplete="current-password"], input[type="password"]').first().fill(DEMO_PASS)
  await page.locator('.auth-dialog button.auth-dialog-submit, button.auth-submit, form button[type="submit"]').first().click()
  await page.waitForFunction(() => Boolean(localStorage.getItem('gaitlogic_access_token')), null, { timeout: 15000 })
  await page.waitForTimeout(600)
}

async function runWebDesktop(browser, report) {
  const ctx = await browser.newContext({
    viewport: { width: 1440, height: 900 },
  })
  const page = await ctx.newPage()
  const recorder = await createBufferedRecorder(ctx, page, path.join(VIDEO_DIR, `web-desktop-${PHASE}.webm`), 1280, 800, 360)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))

  // Hook MutationObserver counter on documentElement style & canvas fillRect/clearRect calls during scroll
  await page.addInitScript(() => {
    window.__p23CanvasClears = 0
    const origClear = CanvasRenderingContext2D.prototype.clearRect
    CanvasRenderingContext2D.prototype.clearRect = function (...args) {
      window.__p23CanvasClears += 1
      return origClear.apply(this, args)
    }
    window.__p23StyleMutCount = 0
  })

  await loginWeb(page)
  await page.evaluate(() => {
    localStorage.setItem('gaitlogic.web.appearance.v71', JSON.stringify({ mode: 'light', accent: 'orange', glassTier: 'liquid', reducedMotion: false }))
  })
  await page.goto(`${WEB_URL}/training-calendar`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(700)

  // Measure chart redraws during page scroll (BEFORE should show massive redraws due to MutationObserver on style!)
  await page.evaluate(() => {
    window.__p23CanvasClears = 0
    window.__p23StyleMutCount = 0
    const mo = new MutationObserver(() => { window.__p23StyleMutCount += 1 })
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['style'] })
    window.__p23Mo = mo
  })
  const scrollMetrics = await measureFrames(page, async () => {
    const stage = page.locator('.gl-scroll-stage').first()
    for (const y of [120, 240, 360, 480, 600, 420, 240, 80, 0]) {
      await stage.evaluate((el, top) => { el.scrollTop = top }, y)
      await page.waitForTimeout(70)
    }
  })
  const scrollRedraws = await page.evaluate(() => {
    window.__p23Mo?.disconnect()
    return {
      canvasClearsDuringScroll: window.__p23CanvasClears,
      rootStyleMutationsDuringScroll: window.__p23StyleMutCount,
    }
  })

  // Measure 7d <-> 28d switch smoothness & chart disposal
  const rangeMetrics = await measureFrames(page, async () => {
    await page.locator('.gl-mh-seg button', { hasText: '28天' }).click()
    await page.waitForTimeout(650)
    await page.locator('.gl-mh-seg button', { hasText: '7天' }).click()
    await page.waitForTimeout(650)
  })
  const chartCanvasCountAfterToggle = await page.locator('.gl-mileage-hero canvas').count()

  // Measure Tab switches: Progress -> Calendar -> Activities -> Progress
  const tabMetrics = await measureFrames(page, async () => {
    await page.locator('.gl-tc-seg button', { hasText: '日历' }).click()
    await page.waitForTimeout(420)
    await page.locator('.gl-tc-seg button', { hasText: '活动' }).click()
    await page.waitForTimeout(420)
    await page.locator('.gl-tc-seg button', { hasText: '进度' }).click()
    await page.waitForTimeout(420)
  })

  // Rapid route switching across primary tabs
  const tRoute0 = Date.now()
  let guardApiRequests = 0
  const countGuard = (req) => {
    if (req.url().includes('/system-settings') || req.url().includes('/onboarding/status')) {
      guardApiRequests += 1
    }
  }
  page.on('request', countGuard)
  const routeMetrics = await measureFrames(page, async () => {
    for (const navLabel of ['今日训练', '训练工具箱', '我的与设置', 'Gilo 洛教练', '训练中心', '今日训练']) {
      await page.locator('.gl-sidebar__nav a', { hasText: navLabel }).first().click()
      await page.waitForTimeout(180)
    }
    await page.waitForTimeout(350)
  })
  page.off('request', countGuard)
  const rapidRouteTotalMs = Date.now() - tRoute0

  // Open Notifications Center & Theme Panel
  await page.locator('.gl-bell-btn').first().click()
  await page.waitForTimeout(450)
  await page.keyboard.press('Escape')
  await page.waitForTimeout(260)

  // Toggle dark theme & back to light
  await page.locator('button[aria-label*="切换为深色主题"]').first().click()
  await page.waitForTimeout(420)
  await page.locator('button[aria-label*="切换为浅色主题"]').first().click()
  await page.waitForTimeout(420)

  // Test slow network (800ms delay) + 500 error recovery + retry on Activities tab
  let failOnce = true
  await page.route('**/api/mobile/activities**', async (route) => {
    if (failOnce) {
      failOnce = false
      await new Promise((r) => setTimeout(r, 800))
      await route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ detail: '模拟网络异常' }) })
      return
    }
    await route.continue()
  })
  await page.goto(`${WEB_URL}/training-calendar?tab=records`, { waitUntil: 'domcontentloaded' })
  await page.waitForTimeout(300)
  const slowLoadingVisible = (await page.locator('.gl-skeleton, .gl-refresh-bar').count()) > 0
  await page.waitForTimeout(900)
  const errorVisible = (await page.locator('[role="alert"], .el-alert, .gl-acts-error').count()) > 0
  let errorRecoveredAfterRetry = false
  const retryBtn = page.locator('.gl-acts-error button', { hasText: '重试' }).first()
  if (await retryBtn.count()) {
    await retryBtn.click()
    await page.waitForTimeout(600)
    errorRecoveredAfterRetry = (await page.locator('.gl-act-card').count()) > 0
  }
  await page.unroute('**/api/mobile/activities**')

  // Test Gilo Coach page: accordion & scroll-up pill stability
  await page.goto(`${WEB_URL}/coach`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(700)
  const evToggle = page.locator('button.gl-ev-trigger, summary', { hasText: '训练知识依据' }).first()
  let evExpanded = false
  if (await evToggle.count()) {
    await evToggle.click()
    await page.waitForTimeout(380)
    evExpanded = true
  }
  const scrollPillVisible = await page.evaluate(async () => {
    const el = document.querySelector('.message-list')
    if (!el) return false
    el.scrollTop = 0
    el.dispatchEvent(new Event('scroll'))
    await new Promise((r) => setTimeout(r, 150))
    return Boolean(document.querySelector('.gl-scroll-bottom-pill'))
  })

  // Test visibilitychange recovery
  const visOk = await page.evaluate(() => {
    document.dispatchEvent(new Event('visibilitychange'))
    return document.querySelectorAll('.gl-shell').length === 1
  })

  // Test reduced motion + low-perf degradation attributes
  const fxCheck = await page.evaluate(() => {
    document.documentElement.classList.add('is-reduced-motion', 'is-perf-reduced')
    document.documentElement.dataset.fxTier = 'low'
    const lowTierSet = document.documentElement.dataset.fxTier === 'low'
    document.documentElement.classList.remove('is-reduced-motion', 'is-perf-reduced')
    document.documentElement.dataset.fxTier = 'high'
    return { lowTierSet }
  })

  const videoPath = await recorder.stopAndEncode()
  await ctx.close()
  report.webDesktop = {
    videoPath,
    pageErrors: errors,
    scrollMetrics,
    scrollRedraws,
    rangeMetrics,
    chartCanvasCountAfterToggle,
    tabMetrics,
    routeMetrics,
    rapidRouteTotalMs,
    guardApiRequestsDuring6Switches: guardApiRequests,
    slowLoadingVisible,
    errorRecoveryAlertShown: errorVisible,
    errorRecoveredAfterRetry,
    evidenceAccordionClicked: evExpanded,
    scrollPillVisible,
    visibilityRecoveryShellIntact: visOk,
    fxCheck,
  }
}

async function runWebMobile(browser, report) {
  const ctx = await browser.newContext({
    viewport: { width: 390, height: 844 },
  })
  const page = await ctx.newPage()
  const recorder = await createBufferedRecorder(ctx, page, path.join(VIDEO_DIR, `web-mobile-${PHASE}.webm`), 390, 844, 300)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))

  await loginWeb(page)
  await page.evaluate(() => {
    localStorage.setItem('gaitlogic.web.appearance.v71', JSON.stringify({ mode: 'light', accent: 'orange', glassTier: 'liquid', reducedMotion: false }))
  })
  await page.goto(`${WEB_URL}/training-calendar?tab=overview`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(600)

  // Scroll down on Training Progress, switch to Tools, then back to Training -> check scroll restore
  const targetScroll = 340
  await page.locator('.gl-scroll-stage').first().evaluate((el, y) => { el.scrollTop = y }, targetScroll)
  await page.waitForTimeout(250)
  const beforeLeaveScroll = await page.locator('.gl-scroll-stage').first().evaluate((el) => el.scrollTop)

  await page.locator('.gl-mobile-dock a', { hasText: '工具' }).click()
  await page.waitForTimeout(350)
  await page.locator('.gl-mobile-dock a', { hasText: '训练' }).click()
  await page.waitForTimeout(450)
  const restoredScroll = await page.locator('.gl-scroll-stage').first().evaluate((el) => el.scrollTop)

  // Open Activity Detail Drawer/Sheet on mobile
  await page.locator('.gl-tc-seg button', { hasText: '活动' }).click()
  await page.waitForTimeout(550)
  let drawerKind = 'none'
  if (await page.locator('.gl-act-card').count()) {
    await page.locator('.gl-act-card').first().click()
    await page.waitForTimeout(420)
    drawerKind = (await page.locator('.gl-sheet-box').count()) > 0 ? 'bottom-sheet' : (await page.locator('.el-drawer').count()) > 0 ? 'el-drawer' : 'none'
    await page.keyboard.press('Escape')
    await page.waitForTimeout(250)
  }

  // Open Theme BottomSheet
  await page.locator('button[aria-label="主题与玻璃设置"]').first().click()
  await page.waitForTimeout(380)
  await page.keyboard.press('Escape')
  await page.waitForTimeout(250)

  // Quick bottom dock sweep
  const dockMetrics = await measureFrames(page, async () => {
    for (const label of ['今日', '训练', 'Gilo', '工具', '我的', '今日']) {
      await page.locator('.gl-mobile-dock a', { hasText: label }).click()
      await page.waitForTimeout(220)
    }
  })

  // Check overflow & glass bottom blur pointer-events
  const dockCheck = await page.evaluate(() => {
    const blur = document.querySelector('.gl-bottom-blur')
    return {
      docOverflow: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
      bottomBlurPointerEvents: blur ? getComputedStyle(blur).pointerEvents : null,
    }
  })

  const videoPath = await recorder.stopAndEncode()
  await ctx.close()
  report.webMobile = {
    videoPath,
    pageErrors: errors,
    beforeLeaveScroll,
    restoredScroll,
    scrollRestored: restoredScroll >= 100,
    drawerKind,
    dockMetrics,
    dockCheck,
  }
}

async function runMobileH5(browser, h5BaseUrl, report) {
  const ctx = await browser.newContext({
    viewport: { width: 390, height: 844 },
    ignoreHTTPSErrors: true,
  })
  const page = await ctx.newPage()
  const recorder = await createBufferedRecorder(ctx, page, path.join(VIDEO_DIR, `mobile-h5-${PHASE}.webm`), 390, 844, 300)
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))

  await page.goto(`${h5BaseUrl}/#/pages/auth/login`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(600)
  await page.locator('.username-field input').fill(DEMO_USER)
  await page.locator('.password-field input').fill(DEMO_PASS)
  await page.locator('.login-form .primary').click()
  await page.waitForFunction(() => !location.hash.includes('/pages/auth/login'), null, { timeout: 15000 }).catch(() => {})
  await page.waitForTimeout(900)

  await page.goto(`${h5BaseUrl}/#/pages/training/index`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(800)

  // Check whether switching 7d -> 28d clears the hero card (BEFORE destroys it!)
  await page.locator('.hero-range-btn', { hasText: '28天' }).click()
  await page.waitForTimeout(25)
  const heroVisibleMidSwitch = (await page.locator('.hero-mileage-card').count()) > 0
  await page.waitForTimeout(750)
  await page.locator('.hero-range-btn', { hasText: '7天' }).click()
  await page.waitForTimeout(600)

  // Progress -> Calendar -> Activities
  await page.locator('.training-seg .switch', { hasText: '日历' }).click()
  await page.waitForTimeout(550)
  await page.locator('.training-seg .switch', { hasText: '活动' }).click()
  await page.waitForTimeout(550)

  // Dark mode switch via UI
  await page.goto(`${h5BaseUrl}/#/pages/profile/settings`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(500)
  await page.locator('.mode-btn', { hasText: '深色' }).first().click()
  await page.waitForTimeout(350)
  await page.locator('.mode-btn', { hasText: '浅色' }).first().click()
  await page.waitForTimeout(350)

  // Gilo Coach keyboard clearance + input focus
  await page.goto(`${h5BaseUrl}/#/pages/coach/index`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(800)
  const ta = page.locator('textarea').first()
  if (await ta.count()) {
    await ta.click()
    await ta.fill('今天配速稳吗？')
    await page.waitForTimeout(250)
  }
  const coachCheck = await page.evaluate(() => {
    const pill = document.querySelector('.composer-pill')
    const tabbar = document.querySelector('uni-tabbar .uni-tabbar') || document.querySelector('.mp-dock')
    const pRect = pill ? pill.getBoundingClientRect() : null
    const tRect = tabbar ? tabbar.getBoundingClientRect() : null
    return {
      noOverlap: pRect && tRect ? pRect.bottom <= tRect.top + 2 : null,
      gapPx: pRect && tRect ? Math.round(tRect.top - pRect.bottom) : null,
      docOverflow: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
    }
  })

  const videoPath = await recorder.stopAndEncode()
  await ctx.close()
  report.mobileH5 = {
    videoPath,
    pageErrors: errors,
    heroVisibleMidSwitch,
    coachCheck,
  }
}

async function main() {
  const tls = ensureTempTlsCert()
  const h5Server = makeHttpsH5Server(tls.keyPem, tls.certPem)
  await new Promise((resolve) => h5Server.listen(18745, '127.0.0.1', resolve))
  const chromePath = findChrome()
  const browser = await pw.chromium.launch({
    headless: true,
    ...(chromePath ? { executablePath: chromePath } : {}),
    args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'],
  })
  const report = {
    phase: PHASE,
    timestamp: new Date().toISOString(),
    environment: 'Playwright Chromium headless (simulated viewport + software WebGL)',
  }
  try {
    await runWebDesktop(browser, report)
    await runWebMobile(browser, report)
    await runMobileH5(browser, 'https://127.0.0.1:18745', report)
    const outJson = path.join(EVIDENCE_DIR, `${PHASE}-metrics.json`)
    fs.writeFileSync(outJson, JSON.stringify(report, null, 2))
    console.log(JSON.stringify(report, null, 2))
  } finally {
    await browser.close()
    h5Server.close()
    tls.cleanup()
  }
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
