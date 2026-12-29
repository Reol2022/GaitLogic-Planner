const fs = require('node:fs')
const path = require('node:path')
const http = require('node:http')
const https = require('node:https')
const pw = require(path.resolve(__dirname, '../../../mobile/node_modules/playwright'))

const H5_DIST = path.resolve(__dirname, '../../../mobile/dist/build/h5')
const API_TARGET = process.env.API_TARGET || 'http://127.0.0.1:18732'
const OUT_DIR = path.resolve(__dirname, '../evidence/phase22')
const DEMO_USER = 'v71_preview'
const DEMO_PASS = 'PreviewPass!2026'

fs.mkdirSync(OUT_DIR, { recursive: true })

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

function startStaticWithProxy() {
  // Generate self-signed cert? No, mobile/src/config/environment.ts allows https: location.origin + '/api'
  // Use Node + OpenSSL or reuse Playwright's proxy via page.route? Better: check if mobile/scripts/test_server.py exists,
  // or just serve HTTP and override uni storage api key OR use Python ssl cert.
  // Actually simplest: start a Node HTTP server that serves H5_DIST and proxies /api, AND inject api URL?
  // No — environment.ts strictly requires https://! So let's generate a quick self-signed cert via openssl/cryptography.
  throw new Error('use startHttpsServer')
}

function findChrome() {
  return [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files\\Microsoft\\Edge\\msedge.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\msedge.exe',
  ].find((p) => fs.existsSync(p))
}

function makeHttpsServer(keyPem, certPem) {
  const apiUrl = new URL(API_TARGET)
  const server = https.createServer({ key: keyPem, cert: certPem }, (req, res) => {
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
  return server
}

async function runAudit(baseUrl) {
  const chromePath = findChrome()
  const browser = await pw.chromium.launch({
    headless: true,
    ...(chromePath ? { executablePath: chromePath } : {}),
    args: ['--no-sandbox'],
  })
  const report = { checks: {}, pageErrors: [], consoleErrors: [] }
  try {
    const ctx = await browser.newContext({
      viewport: { width: 390, height: 844 },
      ignoreHTTPSErrors: true,
    })
    const page = await ctx.newPage()
    page.on('pageerror', (e) => report.pageErrors.push(e.message))
    page.on('console', (m) => { if (m.type() === 'error') report.consoleErrors.push(m.text()) })

    // Login via UI
    await page.goto(`${baseUrl}/#/pages/auth/login`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(800)
    await page.locator('.username-field input').fill(DEMO_USER)
    await page.locator('.password-field input').fill(DEMO_PASS)
    await page.locator('.login-form .primary').click()
    await page.waitForFunction(() => !location.hash.includes('/pages/auth/login'), null, { timeout: 15000 }).catch(() => {})
    await page.waitForTimeout(1200)

    // 1. Mobile H5 Training Progress (Light mode — verify warm mileage card!)
    await page.evaluate(() => {
      localStorage.setItem('gaitlogic.unified.appearance.v71', JSON.stringify({ mode: 'light', accent: 'orange', reduced: false }))
    })
    await page.goto(`${baseUrl}/#/pages/training/index`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(1200)
    const lightBg = await page.evaluate(() => {
      const el = document.querySelector('.hero-mileage-card')
      return el ? { bgColor: getComputedStyle(el).backgroundColor, bgImage: getComputedStyle(el).backgroundImage } : null
    })
    report.checks.mobileMileageCardLight = lightBg
    await page.screenshot({ path: path.join(OUT_DIR, 'mobile-training-progress-light-390.png') })

    // Switch to Calendar tab
    await page.locator('.training-seg .switch', { hasText: '日历' }).click()
    await page.waitForTimeout(1000)
    await page.screenshot({ path: path.join(OUT_DIR, 'mobile-training-calendar-390.png') })

    // Switch to Activities tab
    await page.locator('.training-seg .switch', { hasText: '活动' }).click()
    await page.waitForTimeout(1000)
    const mobActCount = await page.locator('.activity-card').count()
    report.checks.mobileActivityCardCount = mobActCount
    await page.screenshot({ path: path.join(OUT_DIR, 'mobile-training-activities-390.png') })

    // 2. Mobile H5 Training Progress (Dark mode via real UI toggle on Profile page)
    await page.goto(`${baseUrl}/#/pages/profile/settings`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(900)
    await page.locator('.mode-btn', { hasText: '深色' }).first().click()
    await page.waitForTimeout(500)
    await page.goto(`${baseUrl}/#/pages/training/index`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(900)
    await page.locator('.training-seg .switch', { hasText: '进度' }).click()
    await page.waitForTimeout(1100)
    const darkBg = await page.evaluate(() => {
      const el = document.querySelector('.hero-mileage-card')
      return el ? { bgColor: getComputedStyle(el).backgroundColor, bgImage: getComputedStyle(el).backgroundImage } : null
    })
    report.checks.mobileMileageCardDark = darkBg
    await page.screenshot({ path: path.join(OUT_DIR, 'mobile-training-progress-dark-390.png') })

    // 3. Mobile H5 Status page (restore light mode via UI)
    await page.goto(`${baseUrl}/#/pages/profile/settings`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(800)
    await page.locator('.mode-btn', { hasText: '浅色' }).first().click()
    await page.waitForTimeout(400)
    await page.goto(`${baseUrl}/#/pages/workspace/status`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(1000)
    const statusText = await page.locator('body').innerText()
    report.checks.mobileStatusHasNoRawQualityEnum = !statusText.includes('HIGH') && !statusText.includes('MEDIUM') && !statusText.includes('Asia/Shanghai')
    await page.screenshot({ path: path.join(OUT_DIR, 'mobile-status-390.png') })

    // 4. Mobile H5 Gilo Coach (Light mode — real click, type, verify zero overlap with TabBar, single thread, no data-notes)
    await page.goto(`${baseUrl}/#/pages/coach/index`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(1200)
    const coachLayout = await page.evaluate(() => {
      const bodyText = document.body.innerText
      const pill = document.querySelector('.composer-pill')
      const tabbar = document.querySelector('uni-tabbar .uni-tabbar') || document.querySelector('.mp-dock')
      const pillRect = pill ? pill.getBoundingClientRect() : null
      const tabRect = tabbar ? tabbar.getBoundingClientRect() : null
      return {
        hasNewChat: bodyText.includes('新对话'),
        hasDrawerToggle: bodyText.includes('管理会话'),
        hasDataNotes: bodyText.includes('数据说明'),
        pillBottom: pillRect ? Math.round(pillRect.bottom) : null,
        tabTop: tabRect ? Math.round(tabRect.top) : null,
        gapPx: pillRect && tabRect ? Math.round(tabRect.top - pillRect.bottom) : null,
        noOverlap: pillRect && tabRect ? pillRect.bottom <= tabRect.top + 2 : null,
      }
    })
    report.checks.mobileCoachLayout = coachLayout

    // Real click & type into textarea!
    const ta = page.locator('textarea').first()
    await ta.click()
    await ta.fill('我今天跑什么？')
    await page.waitForTimeout(250)
    const sendBtn = page.locator('.send-button').first()
    const disabledAttr = await sendBtn.getAttribute('disabled')
    report.checks.mobileCoachSendEnabled = disabledAttr === null && !(await sendBtn.evaluate((el) => el.classList.contains('send-button-disabled')))
    await page.screenshot({ path: path.join(OUT_DIR, 'mobile-coach-light-390.png') })

    // Dark mode Gilo
    await page.goto(`${baseUrl}/#/pages/profile/settings`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(800)
    await page.locator('.mode-btn', { hasText: '深色' }).first().click()
    await page.waitForTimeout(400)
    await page.goto(`${baseUrl}/#/pages/coach/index`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(1100)
    await page.screenshot({ path: path.join(OUT_DIR, 'mobile-coach-dark-390.png') })

    await ctx.close()
    fs.writeFileSync(path.join(OUT_DIR, 'phase22-mobile-h5-audit.json'), JSON.stringify(report, null, 2))
    console.log(JSON.stringify(report, null, 2))
  } finally {
    await browser.close()
  }
}

async function main() {
  const keyPem = fs.readFileSync(process.env.TLS_KEY)
  const certPem = fs.readFileSync(process.env.TLS_CERT)
  const server = makeHttpsServer(keyPem, certPem)
  await new Promise((resolve) => server.listen(18744, '127.0.0.1', resolve))
  try {
    await runAudit('https://127.0.0.1:18744')
  } finally {
    server.close()
  }
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
