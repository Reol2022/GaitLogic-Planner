const fs = require('node:fs')
const path = require('node:path')
const pw = require(path.resolve(__dirname, '../../../mobile/node_modules/playwright'))

const WEB_URL = process.env.WEB_URL || 'http://127.0.0.1:5175'
const H5_URL = process.env.H5_URL || 'http://127.0.0.1:5176'
const OUT_DIR = path.resolve(__dirname, '../evidence/phase22')
const DEMO_USER = 'v71_preview'
const DEMO_PASS = 'PreviewPass!2026'

fs.mkdirSync(OUT_DIR, { recursive: true })

function findChrome() {
  return [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files\\Microsoft\\Edge\\MicrosoftEdge.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\msedge.exe',
  ].find((p) => fs.existsSync(p))
}

async function loginWeb(page) {
  await page.goto(`${WEB_URL}/login`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(450)
  await page.locator('input[autocomplete="username"]').first().fill(DEMO_USER)
  await page.locator('input[autocomplete="current-password"], input[type="password"]').first().fill(DEMO_PASS)
  await page.locator('.auth-dialog button.auth-dialog-submit, button.auth-submit, form button[type="submit"]').first().click()
  await page.waitForFunction(() => Boolean(localStorage.getItem('gaitlogic_access_token')), null, { timeout: 15000 })
  await page.waitForTimeout(700)
}

async function setWebTheme(page, mode, accent = 'orange') {
  await page.evaluate(
    ({ mode, accent }) => {
      localStorage.setItem('gaitlogic.web.appearance.v71', JSON.stringify({ mode, accent, glassTier: 'liquid', reducedMotion: false }))
    },
    { mode, accent },
  )
  await page.reload({ waitUntil: 'networkidle' })
  await page.waitForTimeout(600)
}

async function runWebAudit(browser) {
  const report = { checks: {}, overflows: [], consoleErrors: [], pageErrors: [] }
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => report.pageErrors.push(e.message))
  page.on('console', (m) => { if (m.type() === 'error') report.consoleErrors.push(m.text()) })

  await loginWeb(page)
  await setWebTheme(page, 'light', 'orange')

  // 1. Web Training Center - default Progress tab (1440 light)
  await page.goto(`${WEB_URL}/training-calendar`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(900)
  const defaultTabText = await page.locator('.gl-tc-seg button.is-active').innerText().catch(() => '')
  report.checks.webDefaultTabIsProgress = defaultTabText.trim() === '进度'
  await page.screenshot({ path: path.join(OUT_DIR, 'web-training-progress-light-1440.png') })

  // Switch to 28d rolling mileage
  await page.locator('.gl-mh-seg button', { hasText: '28天' }).click()
  await page.waitForTimeout(750)
  await page.screenshot({ path: path.join(OUT_DIR, 'web-training-progress-28d-1440.png') })

  // 2. Web Training Center - Calendar tab (1440 light)
  await page.locator('.gl-tc-seg button', { hasText: '日历' }).click()
  await page.waitForTimeout(850)
  await page.screenshot({ path: path.join(OUT_DIR, 'web-training-calendar-light-1440.png') })

  // 3. Web Training Center - Activities tab (1440 light) + open detail drawer
  await page.locator('.gl-tc-seg button', { hasText: '活动' }).click()
  await page.waitForTimeout(850)
  const actCardCount = await page.locator('.gl-act-card').count()
  report.checks.webActivityCardCount = actCardCount
  await page.screenshot({ path: path.join(OUT_DIR, 'web-training-activities-light-1440.png') })
  if (actCardCount > 0) {
    await page.locator('.gl-act-card').first().click()
    await page.waitForTimeout(550)
    await page.screenshot({ path: path.join(OUT_DIR, 'web-training-activity-drawer-1440.png') })
    await page.keyboard.press('Escape')
    await page.waitForTimeout(250)
  }

  // 4. Web Training Center - Dark Mode (1440)
  await setWebTheme(page, 'dark', 'orange')
  await page.goto(`${WEB_URL}/training-calendar`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(900)
  await page.screenshot({ path: path.join(OUT_DIR, 'web-training-progress-dark-1440.png') })

  // 5. Runner State page (dark & light)
  await page.goto(`${WEB_URL}/runner-state`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(800)
  await page.screenshot({ path: path.join(OUT_DIR, 'web-runner-state-dark-1440.png') })
  await setWebTheme(page, 'light', 'orange')
  await page.goto(`${WEB_URL}/runner-state`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(800)
  await page.screenshot({ path: path.join(OUT_DIR, 'web-runner-state-light-1440.png') })

  // 6. Responsive checks across 390, 768, 1280, 1920
  for (const vp of [
    { width: 390, height: 844, tag: '390' },
    { width: 768, height: 1024, tag: '768' },
    { width: 1280, height: 800, tag: '1280' },
    { width: 1920, height: 1080, tag: '1920' },
  ]) {
    await page.setViewportSize({ width: vp.width, height: vp.height })
    await page.goto(`${WEB_URL}/training-calendar?tab=overview`, { waitUntil: 'networkidle' })
    await page.waitForTimeout(750)
    const ov = await page.evaluate(() => ({
      docOverflow: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
    }))
    report.overflows.push({ vp: vp.tag, tab: 'overview', ...ov })
    if (vp.tag === '390' || vp.tag === '1920') {
      await page.screenshot({ path: path.join(OUT_DIR, `web-training-progress-${vp.tag}.png`) })
    }
    if (vp.tag === '390') {
      await page.locator('.gl-tc-seg button', { hasText: '日历' }).click()
      await page.waitForTimeout(650)
      await page.screenshot({ path: path.join(OUT_DIR, 'web-training-calendar-390.png') })
      await page.locator('.gl-tc-seg button', { hasText: '活动' }).click()
      await page.waitForTimeout(650)
      await page.screenshot({ path: path.join(OUT_DIR, 'web-training-activities-390.png') })
    }
  }

  // 7. Web Gilo coach check (click, type, verify send button enabled)
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto(`${WEB_URL}/coach`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(800)
  const input = page.locator('textarea.el-textarea__inner').first()
  await input.click()
  await input.fill('我今天跑什么？')
  const sendEnabled = await page.locator('button.gl-composer-send').isEnabled()
  report.checks.webCoachInputInteractive = sendEnabled
  await page.screenshot({ path: path.join(OUT_DIR, 'web-coach-1440.png') })

  await ctx.close()
  return report
}

async function main() {
  const chromePath = findChrome()
  const browser = await pw.chromium.launch({
    headless: true,
    ...(chromePath ? { executablePath: chromePath } : {}),
    args: ['--no-sandbox', '--enable-webgl'],
  })
  try {
    const webReport = await runWebAudit(browser)
    const outPath = path.join(OUT_DIR, 'phase22-web-audit.json')
    fs.writeFileSync(outPath, JSON.stringify({ timestamp: new Date().toISOString(), webReport }, null, 2))
    console.log(JSON.stringify(webReport, null, 2))
  } finally {
    await browser.close()
  }
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
