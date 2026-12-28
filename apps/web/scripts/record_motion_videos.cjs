const { spawn } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')
const pw = require(path.resolve(__dirname, '../../../mobile/node_modules/playwright'))

const BASE_URL = process.env.PREVIEW_URL || 'http://127.0.0.1:5174'
const VIDEO_DIR = path.resolve(__dirname, '../evidence/videos')
const FFMPEG_BIN = process.env.FFMPEG_BIN || 'ffmpeg'
const DEMO_USER = 'v71_preview'
const DEMO_PASS = 'PreviewPass!2026'

fs.mkdirSync(VIDEO_DIR, { recursive: true })

function findChrome() {
  return [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  ].find((p) => fs.existsSync(p))
}

async function createBufferedRecorder(context, page, outPath, width, height, maxFrames = 120) {
  const frames = []
  let stopped = false
  const cdp = await context.newCDPSession(page)
  cdp.on('Page.screencastFrame', async ({ data, sessionId }) => {
    if (!stopped && frames.length < maxFrames) {
      frames.push(Buffer.from(data, 'base64'))
    }
    try { await cdp.send('Page.screencastFrameAck', { sessionId }) } catch {}
  })
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 78, everyNthFrame: 2 })

  return {
    stopAndEncode: async () => {
      stopped = true
      try { await cdp.send('Page.stopScreencast') } catch {}
      try { await cdp.detach() } catch {}
      if (frames.length < 2) return { path: null, frames: frames.length, sizeBytes: 0, error: 'TOO_FEW_FRAMES' }
      return await new Promise((resolve) => {
        const proc = spawn(
          FFMPEG_BIN,
          [
            '-y',
            '-f', 'image2pipe',
            '-vcodec', 'mjpeg',
            '-framerate', '10',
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
        let stderr = ''
        let finished = false
        const done = (res) => {
          if (finished) return
          finished = true
          clearTimeout(timer)
          resolve(res)
        }
        const timer = setTimeout(() => {
          try { proc.kill('SIGKILL') } catch {}
          done({ path: null, frames: frames.length, sizeBytes: 0, error: 'ENCODE_TIMEOUT_30S' })
        }, 30000)

        proc.stdin.on('error', () => {})
        proc.stderr.on('data', (d) => { stderr += d.toString() })
        proc.on('error', (err) => done({ path: null, frames: frames.length, sizeBytes: 0, error: err.message }))
        proc.on('close', (code) => {
          const sizeBytes = fs.existsSync(outPath) ? fs.statSync(outPath).size : 0
          done({
            path: code === 0 && sizeBytes > 0 ? outPath : null,
            frames: frames.length,
            sizeBytes,
            exitCode: code,
            ...(sizeBytes === 0 ? { stderr: stderr.slice(-600) } : {}),
          })
        })

        // Write buffered frames sequentially with backpressure drain handling
        let i = 0
        const writeNext = () => {
          while (i < frames.length && !finished) {
            const ok = proc.stdin.write(frames[i++])
            if (!ok) {
              proc.stdin.once('drain', writeNext)
              return
            }
          }
          if (!finished) {
            try { proc.stdin.end() } catch {}
          }
        }
        writeNext()
      })
    },
  }
}

async function login(page) {
  await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(350)
  await page.locator('input[autocomplete="username"]').first().fill(DEMO_USER)
  await page.locator('input[autocomplete="current-password"], input[type="password"]').first().fill(DEMO_PASS)
  await page.locator('.auth-dialog button.auth-dialog-submit, button.auth-submit').first().click()
  await page.waitForFunction(() => Boolean(localStorage.getItem('gaitlogic_access_token')), null, { timeout: 10000 })
  await page.waitForTimeout(700)
  if (!page.url().includes('/today')) await page.goto(`${BASE_URL}/today`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(700)
}

async function run() {
  const browser = await pw.chromium.launch({
    headless: true,
    executablePath: findChrome(),
    args: ['--no-sandbox', '--enable-webgl'],
  })
  const results = {}
  try {
    // 1. Desktop recording (encoded to 960x600 VP9 WebM for fast crisp playback)
    const dCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
    const dPage = await dCtx.newPage()
    await login(dPage)
    const dRec = await createBufferedRecorder(dCtx, dPage, path.join(VIDEO_DIR, 'desktop-interactions.webm'), 960, 600, 120)

    await dPage.evaluate(() => {
      const sc = document.querySelector('.gl-scroll-stage')
      if (!sc) return
      let i = 0
      const t = setInterval(() => {
        i++
        sc.scrollTop = i <= 12 ? i * 20 : (24 - i) * 20
        if (i >= 24) clearInterval(t)
      }, 45)
    })
    await dPage.waitForTimeout(1200)
    await dPage.locator('.gl-area-coach').hover()
    await dPage.waitForTimeout(350)
    await dPage.locator('button[aria-label="主题与玻璃设置"]').click()
    await dPage.waitForTimeout(450)
    await dPage.locator('.gl-dialog-panel button[role="tab"]:has-text("深色")').click()
    await dPage.waitForTimeout(400)
    await dPage.locator('.gl-dialog-panel button[aria-label="科技青"]').click()
    await dPage.waitForTimeout(450)
    await dPage.locator('.gl-dialog-panel button[role="tab"]:has-text("浅色")').click()
    await dPage.waitForTimeout(300)
    await dPage.locator('.gl-dialog-panel button[aria-label="竞速橙"]').click()
    await dPage.keyboard.press('Escape')
    await dPage.waitForTimeout(350)
    await dPage.keyboard.press('Control+k')
    await dPage.waitForTimeout(450)
    await dPage.keyboard.press('Escape')
    await dPage.waitForTimeout(300)
    await dPage.locator('.gl-sidebar a:has-text("Gilo 洛教练")').click()
    await dPage.waitForTimeout(800)
    if (await dPage.locator('button.term').count()) {
      await dPage.locator('button.term').first().click()
      await dPage.waitForTimeout(600)
      await dPage.keyboard.press('Escape')
      await dPage.waitForTimeout(250)
    }
    if (await dPage.locator('.evidence-details summary').count()) {
      await dPage.locator('.evidence-details summary').first().click()
      await dPage.waitForTimeout(500)
    }
    results.desktop = await dRec.stopAndEncode()
    await dCtx.close()

    // 2. Mobile recording (390x844 VP9 WebM)
    const mCtx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true })
    const mPage = await mCtx.newPage()
    await login(mPage)
    const mRec = await createBufferedRecorder(mCtx, mPage, path.join(VIDEO_DIR, 'mobile-interactions.webm'), 390, 844, 120)

    await mPage.evaluate(() => {
      const sc = document.querySelector('.gl-scroll-stage')
      if (!sc) return
      let i = 0
      const t = setInterval(() => {
        i++
        sc.scrollTop = i <= 12 ? i * 24 : (24 - i) * 24
        if (i >= 24) clearInterval(t)
      }, 45)
    })
    await mPage.waitForTimeout(1200)
    await mPage.locator('button[aria-label="主题与玻璃设置"]').click()
    await mPage.waitForTimeout(500)
    const hb = await mPage.locator('.gl-sheet-head').boundingBox()
    if (hb) {
      const x = hb.x + hb.width / 2
      const y = hb.y + 18
      await mPage.mouse.move(x, y)
      await mPage.mouse.down()
      await mPage.mouse.move(x, y + 85, { steps: 8 })
      await mPage.waitForTimeout(220)
      await mPage.mouse.up()
      await mPage.waitForTimeout(480)
      await mPage.mouse.move(x, y)
      await mPage.mouse.down()
      await mPage.mouse.move(x, y + 210, { steps: 8 })
      await mPage.mouse.up()
      await mPage.waitForTimeout(450)
    }
    await mPage.locator('.gl-mobile-dock a:has-text("Gilo")').click()
    await mPage.waitForTimeout(800)
    await mPage.locator('button[aria-label="切换为深色主题"]').click()
    await mPage.waitForTimeout(500)
    await mPage.locator('button[aria-label="切换为浅色主题"]').click()
    await mPage.waitForTimeout(450)
    await mPage.locator('.gl-mobile-dock a:has-text("今日")').click()
    await mPage.waitForTimeout(500)
    results.mobile = await mRec.stopAndEncode()
    await mCtx.close()
  } finally {
    await browser.close()
  }
  console.log(JSON.stringify(results, null, 2))
}

run().catch((err) => {
  console.error(err)
  process.exit(1)
})
