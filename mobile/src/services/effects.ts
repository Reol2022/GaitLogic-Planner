// H5-only progressive visual effects controller:
// - Scroll-reactive frosted headers & parallax ambient orbs (--scroll-p, --scroll-y)
// - Interactive liquid-glass floating dock specular glow (--mx, --my, --glow) & elastic pill (--at, .stretching)

let initialized = false

export function initVisualEffects(): void {
  // #ifdef H5
  if (initialized || typeof window === 'undefined' || typeof document === 'undefined') return
  initialized = true

  const root = document.documentElement
  let rafId = 0
  let pendingTop = 0

  const commitScroll = () => {
    rafId = 0
    const y = Math.max(0, pendingTop)
    const progress = Math.min(1, y / 48)
    root.style.setProperty('--scroll-p', progress.toFixed(3))
    root.style.setProperty('--scroll-y', Math.min(600, y).toFixed(1))
  }

  const onScroll = (event: Event) => {
    const target = event.target as HTMLElement | Document | Window | null
    let top = 0
    if (!target || target === document || target === window) {
      top = window.scrollY || document.documentElement.scrollTop || 0
    } else if (typeof (target as HTMLElement).scrollTop === 'number') {
      top = (target as HTMLElement).scrollTop
    }
    pendingTop = top
    if (!rafId) {
      rafId = window.requestAnimationFrame(commitScroll)
    }
  }

  document.addEventListener('scroll', onScroll, { passive: true, capture: true })
  window.addEventListener('scroll', onScroll, { passive: true })

  // Enhance uni-tabbar floating capsule dock
  let stretchTimer: number | undefined
  let lastIndex = -1
  let boundDock: HTMLElement | null = null

  const findActiveIndex = (dock: HTMLElement): number => {
    const items = dock.querySelectorAll<HTMLElement>('.uni-tabbar__item')
    for (let i = 0; i < items.length; i++) {
      const el = items[i]
      if (el.classList.contains('uni-tabbar__item--active')) return i
      if (el.querySelector('img[src*="-active"]')) return i
    }
    return -1
  }

  const syncDock = (dock: HTMLElement) => {
    const items = dock.querySelectorAll('.uni-tabbar__item')
    if (items.length !== 5) return
    const idx = findActiveIndex(dock)
    if (idx < 0) return
    dock.classList.add('gl-dock-ready')
    dock.style.setProperty('--at', String(idx))
    if (lastIndex !== -1 && lastIndex !== idx) {
      dock.classList.add('stretching')
      if (stretchTimer) window.clearTimeout(stretchTimer)
      stretchTimer = window.setTimeout(() => {
        dock.classList.remove('stretching')
      }, 260)
    }
    lastIndex = idx
  }

  const bindDock = (dock: HTMLElement) => {
    if (boundDock === dock) {
      syncDock(dock)
      return
    }
    boundDock = dock
    dock.addEventListener('pointermove', (e: PointerEvent) => {
      const rect = dock.getBoundingClientRect()
      if (!rect.width || !rect.height) return
      dock.style.setProperty('--mx', `${(e.clientX - rect.left).toFixed(1)}px`)
      dock.style.setProperty('--my', `${(e.clientY - rect.top).toFixed(1)}px`)
      dock.style.setProperty('--glow', '1')
    })
    dock.addEventListener('pointerleave', () => {
      dock.style.setProperty('--glow', '0')
    })
    dock.addEventListener('click', () => {
      window.setTimeout(() => syncDock(dock), 30)
      window.setTimeout(() => syncDock(dock), 180)
    })
    syncDock(dock)
  }

  const tryAttachDock = () => {
    const dock = document.querySelector<HTMLElement>('uni-tabbar .uni-tabbar')
    if (dock) bindDock(dock)
  }

  tryAttachDock()
  if (typeof MutationObserver !== 'undefined') {
    let obsRaf = 0
    const observer = new MutationObserver(() => {
      if (obsRaf) return
      obsRaf = window.requestAnimationFrame(() => {
        obsRaf = 0
        tryAttachDock()
      })
    })
    observer.observe(document.body || document.documentElement, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['src', 'class'],
    })
  }
  window.addEventListener('hashchange', () => {
    pendingTop = 0
    if (!rafId) rafId = window.requestAnimationFrame(commitScroll)
    window.setTimeout(tryAttachDock, 60)
  })
  // #endif
}
