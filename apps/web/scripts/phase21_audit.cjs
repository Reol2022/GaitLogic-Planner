const fs = require('node:fs')
const path = require('node:path')
const pw = require(path.resolve(__dirname, '../../../mobile/node_modules/playwright'))

const BASE_URL = process.env.PREVIEW_URL || 'http://127.0.0.1:5175'
const EVIDENCE_DIR = path.resolve(__dirname, '../evidence/phase21')
const BEFORE_DIR = path.join(EVIDENCE_DIR, 'before')
const AFTER_DIR = path.join(EVIDENCE_DIR, 'after')
const DEMO_USER = 'v71_preview'
const DEMO_PASS = 'PreviewPass!2026'
const MODE = process.argv.includes('--before') ? 'before' : 'after'
const WIDTHS = [320, 390, 430, 768, 1024, 1280, 1440, 1920, 2560]

fs.mkdirSync(BEFORE_DIR, { recursive: true })
fs.mkdirSync(AFTER_DIR, { recursive: true })

function findChrome() {
  return [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  ].find((p) => fs.existsSync(p))
}

async function loginApp(page) {
  await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(450)
  await page.locator('input[autocomplete="username"]').first().fill(DEMO_USER)
  await page.locator('input[autocomplete="current-password"], input[type="password"]').first().fill(DEMO_PASS)
  await page.locator('.auth-dialog button.auth-dialog-submit, button.auth-submit, form button[type="submit"]').first().click()
  await page.waitForFunction(() => Boolean(localStorage.getItem('gaitlogic_access_token')), null, { timeout: 15000 })
  await page.waitForTimeout(800)
  if (!page.url().includes('/today')) {
    await page.goto(`${BASE_URL}/today`, { waitUntil: 'networkidle' })
  }
  await page.waitForTimeout(700)
}

async function waitReady(page, ms = 650) {
  await page.waitForLoadState('networkidle').catch(() => {})
  await page.waitForTimeout(ms)
}

async function setTheme(page, mode, accent = 'orange') {
  await page.evaluate(
    ({ mode, accent }) => {
      const key = 'gaitlogic.web.appearance.v71'
      localStorage.setItem(key, JSON.stringify({ mode, accent, glassTier: 'liquid', reducedMotion: false }))
    },
    { mode, accent },
  )
  await page.reload({ waitUntil: 'networkidle' })
  await page.waitForTimeout(650)
}

async function checkOverflow(page) {
  return page.evaluate(() => {
    const stage = document.querySelector('.gl-scroll-stage')
    const docOverflow = Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth)
    const stageOverflow = stage ? Math.max(0, stage.scrollWidth - stage.clientWidth) : 0
    return {
      docScrollW: document.documentElement.scrollWidth,
      docClientW: document.documentElement.clientWidth,
      docOverflow,
      stageScrollW: stage ? stage.scrollWidth : 0,
      stageClientW: stage ? stage.clientWidth : 0,
      stageOverflow,
    }
  })
}

async function runBefore(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await ctx.newPage()
  const errors = []
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`))
  page.on('console', (m) => { if (m.type() === 'error') errors.push(`console: ${m.text()}`) })

  await loginApp(page)
  const captures = [
    { path: '/today', name: 'before-today-1440.png' },
    { path: '/training-calendar', name: 'before-training-calendar-1440.png' },
    { path: '/coach', name: 'before-coach-1440.png' },
    { path: '/my', name: 'before-my-1440.png' },
  ]
  for (const c of captures) {
    await page.goto(`${BASE_URL}${c.path}`, { waitUntil: 'networkidle' })
    await waitReady(page, 900)
    await page.screenshot({ path: path.join(BEFORE_DIR, c.name) })
  }

  // Mobile before captures
  await page.setViewportSize({ width: 390, height: 844 })
  for (const c of [
    { path: '/today', name: 'before-today-390.png' },
    { path: '/coach', name: 'before-coach-390.png' },
    { path: '/my', name: 'before-my-390.png' },
  ]) {
    await page.goto(`${BASE_URL}${c.path}`, { waitUntil: 'networkidle' })
    await waitReady(page, 900)
    await page.screenshot({ path: path.join(BEFORE_DIR, c.name) })
  }

  fs.writeFileSync(path.join(BEFORE_DIR, 'before-summary.json'), JSON.stringify({ timestamp: new Date().toISOString(), errors }, null, 2))
  console.log(JSON.stringify({ mode: 'before', ok: true, errorsCount: errors.length, dir: BEFORE_DIR }))
  await ctx.close()
}

async function runAfter(browser) {
  const report = {
    timestamp: new Date().toISOString(),
    baseUrl: BASE_URL,
    functionalChecks: {},
    responsiveMatrix: [],
    themeMatrix: [],
    motionChecks: {},
    tableAudit: [],
    consoleErrors: [],
    pageErrors: [],
    httpErrors: [],
    http4xx: [],
  }

  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => report.pageErrors.push(e.message))
  page.on('console', (m) => { if (m.type() === 'error') report.consoleErrors.push(m.text()) })
  page.on('response', (res) => {
    const status = res.status()
    if (status >= 500) report.httpErrors.push({ status, url: res.url() })
    else if (status >= 400) report.http4xx.push({ status, url: res.url() })
  })

  await loginApp(page)
  await waitReady(page, 900)

  // 1. Today page: NO top pending banner, bell red dot visible!
  const todayText = await page.locator('main').innerText()
  const bellDotVisible = await page.locator('.gl-bell-dot').isVisible().catch(() => false)
  report.functionalChecks.todayNoPendingBanner = !todayText.includes('项待处理事项') && !todayText.includes('条设备活动需要你确认归属')
  report.functionalChecks.bellDotVisibleWithPending = bellDotVisible
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-today-light-1440.png') })

  // 2. Notification Center (PC Floating Glass Popover)
  await page.locator('.gl-bell-btn').click()
  await page.waitForTimeout(450)
  const popoverVisible = await page.locator('.gl-notif-popover').isVisible().catch(() => false)
  const popoverText = popoverVisible ? await page.locator('.gl-notif-popover').innerText() : ''
  report.functionalChecks.pcNotificationPopoverOpen = popoverVisible
  report.functionalChecks.pcNotificationHasRealItems = popoverText.includes('确认同步活动') || popoverText.includes('设备活动')
  report.functionalChecks.pcNotificationShowsProposal = popoverText.includes('课表提案') || popoverText.includes('待确认')
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-notif-popover-1440.png') })

  // Test read vs completion separation: mark all read -> pending items STILL exist and dot remains (or check state)
  const markReadBtn = page.locator('.gl-notif-mark-all')
  if (await markReadBtn.isVisible() && await markReadBtn.isEnabled()) {
    await markReadBtn.click()
    await page.waitForTimeout(250)
  }
  const afterReadText = popoverVisible ? await page.locator('.gl-notif-popover').innerText() : ''
  report.functionalChecks.markReadPreservesPendingTodos = afterReadText.includes('确认同步活动')
  // Close popover via Escape
  await page.keyboard.press('Escape')
  await page.waitForTimeout(300)

  // 3. Training Calendar: NO MCP 课表提案 block
  await page.goto(`${BASE_URL}/training-calendar`, { waitUntil: 'networkidle' })
  await waitReady(page, 900)
  const calText = await page.locator('main').innerText()
  report.functionalChecks.trainingCalendarNoMcpBlock = !calText.includes('MCP 课表提案')
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-training-calendar-1440.png') })

  // 4. Task Center (/todos): preserves MCP proposal access!
  await page.goto(`${BASE_URL}/todos`, { waitUntil: 'networkidle' })
  await waitReady(page, 900)
  const todoText = await page.locator('main').innerText()
  report.functionalChecks.taskCenterHasMcpProposal = todoText.includes('MCP 课表提案')
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-todos-1440.png') })

  // 5. Gilo Coach (PC): single continuous primary conversation, no left rail, no new-chat/history/search, collapsed knowledge refs
  await page.goto(`${BASE_URL}/coach`, { waitUntil: 'networkidle' })
  await waitReady(page, 950)
  const coachCheck = await page.evaluate(() => {
    const body = document.body.innerText
    const hasLeftRail = Boolean(document.querySelector('.gl-coach-rail--left'))
    const hasRightRail = Boolean(document.querySelector('.gl-coach-rail--right'))
    const hasKnowledgeSummary = body.includes('训练知识依据')
    const knowledgeOpen = Boolean(document.querySelector('.evidence-details')?.hasAttribute('open'))
    const hasFactDisclosure = body.includes('训练事实与统计口径')
    const hasLimitDisclosure = body.includes('数据缺口与回答限制')
    const hasConvMgmt = body.includes('新建对话') || body.includes('回到主对话') || body.includes('历史与话题') || body.includes('更多历史话题')
    const hasRegenerate = body.includes('重新生成')
    const hasCopy = body.includes('复制')
    const hasDeleteTurn = body.includes('删除此轮')
    const knowledgeCardCount = document.querySelectorAll('.card-knowledge_citation').length
    return {
      hasLeftRail,
      hasRightRail,
      hasKnowledgeSummary,
      knowledgeOpen,
      hasFactDisclosure,
      hasLimitDisclosure,
      hasConvMgmt,
      hasRegenerate,
      hasCopy,
      hasDeleteTurn,
      knowledgeCardCount,
    }
  })
  report.functionalChecks.coach = coachCheck
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-coach-1440-ctx-open.png') })

  // Expand knowledge references & capture
  const evSummary = page.locator('.evidence-details summary').first()
  if (await evSummary.isVisible()) {
    await evSummary.click()
    await page.waitForTimeout(300)
  }
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-coach-1440-knowledge-open.png') })

  // Collapse knowledge refs and collapse context rail
  if (await evSummary.isVisible()) await evSummary.click()
  const closeCtx = page.locator('button[aria-label="收起上下文面板"]')
  if (await closeCtx.isVisible()) await closeCtx.click()
  await page.waitForTimeout(300)
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-coach-1440-ctx-closed.png') })

  // Click term popover to verify Teleport unclipped rendering
  const termBtn = page.locator('button.term').first()
  if (await termBtn.isVisible()) {
    await termBtn.click()
    await page.waitForTimeout(300)
    const termDialogVisible = await page.locator('.term-overlay').isVisible().catch(() => false)
    report.functionalChecks.termPopoverVisible = termDialogVisible
    await page.screenshot({ path: path.join(AFTER_DIR, 'after-coach-term-popover-1440.png') })
    await page.keyboard.press('Escape')
    await page.waitForTimeout(200)
  }

  // 6. My & Settings (PC)
  await page.goto(`${BASE_URL}/my`, { waitUntil: 'networkidle' })
  await waitReady(page, 850)
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-my-1440.png') })

  // 7. Key Table & Secondary Pages Audit (PC 1440)
  const pagesToAudit = [
    { path: '/workouts', name: 'workouts' },
    { path: '/cycles', name: 'cycles' },
    { path: '/blocks', name: 'blocks' },
    { path: '/pace-calculator', name: 'pace-calculator' },
    { path: '/pace-rules', name: 'pace-rules' },
    { path: '/data-sync/garmin', name: 'garmin-sync' },
    { path: '/feedback', name: 'feedback' },
    { path: '/dashboard', name: 'dashboard' },
    { path: '/runner-state', name: 'runner-state' },
    { path: '/training-plan', name: 'training-plan' },
    { path: '/tools', name: 'tools' },
    { path: '/ai-coach-preference', name: 'ai-coach-preference' },
    { path: '/runner-memory', name: 'runner-memory' },
    { path: '/training-readiness', name: 'training-readiness' },
    { path: '/data-management', name: 'data-management' },
  ]
  for (const p of pagesToAudit) {
    await page.goto(`${BASE_URL}${p.path}`, { waitUntil: 'networkidle' })
    await waitReady(page, 650)
    const ov = await checkOverflow(page)
    report.tableAudit.push({ page: p.name, path: p.path, viewport: 1440, ...ov })
    if (['workouts', 'cycles', 'garmin-sync', 'pace-calculator', 'runner-state', 'feedback', 'dashboard', 'tools', 'ai-coach-preference'].includes(p.name)) {
      await page.screenshot({ path: path.join(AFTER_DIR, `after-${p.name}-1440.png`) })
    }
  }

  // 8. Responsive 9-viewport matrix on key pages
  const matrixPages = ['/today', '/coach', '/my', '/training-calendar', '/workouts', '/todos']
  for (const w of WIDTHS) {
    const h = w <= 430 ? 844 : w <= 768 ? 1024 : 900
    await page.setViewportSize({ width: w, height: h })
    for (const p of matrixPages) {
      await page.goto(`${BASE_URL}${p}`, { waitUntil: 'networkidle' })
      await waitReady(page, 400)
      const ov = await checkOverflow(page)
      report.responsiveMatrix.push({ viewport: w, height: h, path: p, ...ov, ok: ov.docOverflow === 0 && ov.stageOverflow === 0 })
    }
  }

  // 9. Mobile 390px dedicated screenshots + Mobile Notification BottomSheet + Mobile Coach single header
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`${BASE_URL}/today`, { waitUntil: 'networkidle' })
  await waitReady(page, 700)
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-today-390.png') })

  await page.locator('.gl-bell-btn').click()
  await page.waitForTimeout(450)
  const mobileSheetVisible = await page.locator('.gl-sheet-box').isVisible().catch(() => false)
  report.functionalChecks.mobileNotificationSheetOpen = mobileSheetVisible
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-notif-sheet-390.png') })
  await page.keyboard.press('Escape')
  await page.waitForTimeout(300)

  await page.goto(`${BASE_URL}/coach`, { waitUntil: 'networkidle' })
  await waitReady(page, 750)
  const mobileCoachHeaderCount = await page.evaluate(() => {
    const h1s = [...document.querySelectorAll('h1')].filter((el) => el.offsetParent !== null)
    const coachHead = document.querySelector('.gl-coach-head')
    const coachHeadVisible = coachHead ? getComputedStyle(coachHead).display !== 'none' : false
    return { visibleH1s: h1s.length, coachHeadVisible }
  })
  report.functionalChecks.mobileCoachSingleHeader = mobileCoachHeaderCount.visibleH1s <= 1 && !mobileCoachHeaderCount.coachHeadVisible
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-coach-390.png') })

  // Mobile context sheet trigger
  const mobCtxBtn = page.locator('button[aria-label="训练上下文"]')
  if (await mobCtxBtn.isVisible()) {
    await mobCtxBtn.click()
    await page.waitForTimeout(350)
    await page.screenshot({ path: path.join(AFTER_DIR, 'after-coach-ctx-sheet-390.png') })
    await page.keyboard.press('Escape')
    await page.waitForTimeout(250)
  }

  await page.goto(`${BASE_URL}/my`, { waitUntil: 'networkidle' })
  await waitReady(page, 700)
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-my-390.png') })

  await page.goto(`${BASE_URL}/workouts`, { waitUntil: 'networkidle' })
  await waitReady(page, 650)
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-workouts-390.png') })

  await page.goto(`${BASE_URL}/todos`, { waitUntil: 'networkidle' })
  await waitReady(page, 650)
  await page.screenshot({ path: path.join(AFTER_DIR, 'after-todos-390.png') })

  // 10. Multi-theme matrix (Dark orange, Dark teal, Light blue)
  await page.setViewportSize({ width: 1440, height: 900 })
  for (const t of [
    { mode: 'dark', accent: 'orange', tag: 'dark-orange' },
    { mode: 'dark', accent: 'teal', tag: 'dark-teal' },
    { mode: 'light', accent: 'blue', tag: 'light-blue' },
  ]) {
    await setTheme(page, t.mode, t.accent)
    for (const p of ['/today', '/coach', '/my', '/workouts']) {
      await page.goto(`${BASE_URL}${p}`, { waitUntil: 'networkidle' })
      await waitReady(page, 550)
      const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor)
      const ov = await checkOverflow(page)
      report.themeMatrix.push({ theme: t.tag, path: p, bodyBg: bg, ...ov })
      if ((t.tag === 'dark-orange' && ['/today', '/coach', '/my', '/workouts'].includes(p)) ||
          (t.tag === 'dark-teal' && p === '/today') ||
          (t.tag === 'light-blue' && p === '/my')) {
        await page.screenshot({ path: path.join(AFTER_DIR, `after-${p.replace('/', '')}-${t.tag}-1440.png`) })
      }
    }
  }

  // Restore default light orange & measure scroll-linked header blur + nav spring
  await setTheme(page, 'light', 'orange')
  const measureScrollBlur = async (targetPath) => {
    await page.goto(`${BASE_URL}${targetPath}`, { waitUntil: 'networkidle' })
    await waitReady(page, 600)
    return page.evaluate(async () => {
      const sc = document.querySelector('.gl-scroll-stage')
      const hdr = document.querySelector('.gl-scroll-header')
      const shell = document.querySelector('.gl-shell')
      const waitFrames = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
      const readState = () => ({
        scrollTop: sc ? sc.scrollTop : 0,
        scrollHeight: sc ? sc.scrollHeight : 0,
        clientHeight: sc ? sc.clientHeight : 0,
        scrollP: getComputedStyle(shell || document.documentElement).getPropertyValue('--scroll-p').trim(),
        backdropFilter: hdr ? getComputedStyle(hdr).backdropFilter : 'missing',
      })
      const before = readState()
      if (sc) {
        sc.scrollTop = Math.min(260, Math.max(0, sc.scrollHeight - sc.clientHeight))
        sc.dispatchEvent(new Event('scroll'))
      }
      await waitFrames()
      await new Promise((r) => setTimeout(r, 120))
      const after = readState()
      return { path: location.pathname, before, after, changed: before.backdropFilter !== after.backdropFilter || before.scrollP !== after.scrollP }
    })
  }

  await page.setViewportSize({ width: 1440, height: 900 })
  const desktopBlur = await measureScrollBlur('/my')

  // Mobile scroll-linked header blur & nav spring pill check
  const motionDir = path.join(EVIDENCE_DIR, 'motion')
  fs.mkdirSync(motionDir, { recursive: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`${BASE_URL}/today`, { waitUntil: 'networkidle' })
  await waitReady(page, 500)
  await page.screenshot({ path: path.join(motionDir, 'motion-01-scroll-top.png') })
  const mobileBlur = await measureScrollBlur('/today')
  await page.screenshot({ path: path.join(motionDir, 'motion-02-scroll-blurred.png') })
  report.motionChecks.scrollHeaderBlur = {
    desktop: desktopBlur,
    mobile: mobileBlur,
    changed: desktopBlur.changed || mobileBlur.changed,
  }

  // Notification BottomSheet open keyframe
  await page.evaluate(() => {
    const sc = document.querySelector('.gl-scroll-stage')
    if (sc) { sc.scrollTop = 0; sc.dispatchEvent(new Event('scroll')) }
  })
  await page.waitForTimeout(200)
  await page.locator('.gl-bell-btn').click()
  await page.waitForTimeout(420)
  await page.screenshot({ path: path.join(motionDir, 'motion-03-notif-sheet.png') })
  await page.keyboard.press('Escape')
  await page.waitForTimeout(300)

  // Mobile nav spring pill check + keyframe
  const navPillBefore = await page.evaluate(() => {
    const pill = document.querySelector('.gl-mobile-dock__pill')
    return pill ? getComputedStyle(pill).transform : 'missing'
  })
  await page.locator('.gl-mobile-dock__item').nth(1).click()
  await page.waitForTimeout(120)
  const navStretching = await page.evaluate(() => document.querySelector('.gl-mobile-dock')?.classList.contains('is-stretching') ?? false)
  await page.waitForTimeout(400)
  const navPillAfter = await page.evaluate(() => {
    const pill = document.querySelector('.gl-mobile-dock__pill')
    return pill ? getComputedStyle(pill).transform : 'missing'
  })
  await page.screenshot({ path: path.join(motionDir, 'motion-04-dock-switched.png') })
  report.motionChecks.mobileDockSpring = { before: navPillBefore, after: navPillAfter, stretchingObserved: navStretching, changed: navPillBefore !== navPillAfter }

  // Dark mode transition keyframe
  await page.locator('button[aria-label="切换为深色主题"]').click()
  await page.waitForTimeout(420)
  await page.screenshot({ path: path.join(motionDir, 'motion-05-dark-mode.png') })
  await page.locator('button[aria-label="切换为浅色主题"]').click()
  await page.waitForTimeout(250)

  report.motionChecks.videoRecording = {
    status: 'BLOCKED',
    reason: 'Missing local Playwright ffmpeg-win64.exe and system ffmpeg',
    keyframesDir: motionDir,
  }

  const outPath = path.join(EVIDENCE_DIR, 'phase21-audit.json')
  fs.writeFileSync(outPath, JSON.stringify(report, null, 2))
  const overflowFailures = report.responsiveMatrix.filter((r) => !r.ok)
  await ctx.close()

  console.log(JSON.stringify({
    mode: 'after',
    functionalChecks: report.functionalChecks,
    responsiveTotal: report.responsiveMatrix.length,
    overflowFailures: overflowFailures.length,
    motionChecks: report.motionChecks,
    consoleErrors: report.consoleErrors.length,
    pageErrors: report.pageErrors.length,
    httpErrors: report.httpErrors.length,
    http4xxCount: report.http4xx.length,
    http4xxSample: report.http4xx.slice(0, 15),
    reportPath: outPath,
  }, null, 2))
}

async function main() {
  const chromePath = findChrome()
  const browser = await pw.chromium.launch({
    headless: true,
    ...(chromePath ? { executablePath: chromePath } : {}),
    args: ['--no-sandbox', '--enable-webgl'],
  })
  try {
    if (MODE === 'before') await runBefore(browser)
    else await runAfter(browser)
  } finally {
    await browser.close()
  }
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
