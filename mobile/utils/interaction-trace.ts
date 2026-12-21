export type InteractionArea = 'tabs' | 'training' | 'calendar' | 'gilo' | 'today' | 'sync'
export type InteractionEvent = 'touchstart' | 'touchmove' | 'touchend' | 'touchcancel' | 'gesture-next' | 'gesture-prev' | 'gesture-ignored' | 'tap' | 'shown' | 'hidden' | 'request-start' | 'request-ok' | 'request-failed' | 'request-discarded' | 'cache-hit'
export type InteractionTarget = 'overview' | 'records' | 'calendar' | '7d' | '28d' | 'date' | 'month' | 'week' | 'previous' | 'next' | 'training' | 'series' | 'activity' | 'screen' | 'feed' | 'sync'

/** Only bounded labels; never pass event objects, dates, URLs, identities or errors. */
export function interaction(area: InteractionArea, event: InteractionEvent, target: InteractionTarget): void {
  if (process.env.NODE_ENV === 'development') console.info('[mobile-ux]', JSON.stringify({ area, event, target }))
}
