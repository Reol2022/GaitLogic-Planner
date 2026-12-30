export interface KeyboardEventLike {
  detail?: number | { height?: number | null } | null;
  height?: number | null;
}

export interface KeyboardStateData {
  height: number;
  focusedId: string;
  scrollTarget: string;
  spacerHeight: number;
}

export interface KeyboardController {
  readonly state: KeyboardStateData;
  onKeyboardHeightChange(event?: KeyboardEventLike | null): void;
  onFocus(anchorId: string, event?: KeyboardEventLike | null): void;
  onBlur(): void;
  reset(): void;
}

const MAX_KEYBOARD_HEIGHT = 600;
const SPACER_EXTRA_PX = 28;
const BLUR_DEBOUNCE_MS = 80;

function extractHeight(event?: KeyboardEventLike | null): number | null {
  if (!event) return null;
  const raw = (typeof event.detail === 'number' ? undefined : event.detail?.height) ?? event.height;
  if (typeof raw !== 'number' || !Number.isFinite(raw)) return null;
  return Math.max(0, Math.min(MAX_KEYBOARD_HEIGHT, Math.round(raw)));
}

/**
 * Pure keyboard avoidance controller shared by form pages and the Coach composer.
 * Uses explicit height + bottom spacer + scroll-into-view instead of relying on
 * platform WebView auto-lift (`adjust-position`), preventing double-lift and
 * native input overlay drift on WeChat Mini Program (iOS & Android).
 */
export function createKeyboardState(
  state: KeyboardStateData = { height: 0, focusedId: '', scrollTarget: '', spacerHeight: 0 },
  schedule: (fn: () => void, ms: number) => ReturnType<typeof setTimeout> = (fn, ms) => setTimeout(fn, ms),
  cancel: (handle: ReturnType<typeof setTimeout>) => void = (handle) => clearTimeout(handle),
): KeyboardController {
  let blurTimer: ReturnType<typeof setTimeout> | null = null;

  function clearBlurTimer(): void {
    if (blurTimer !== null) {
      cancel(blurTimer);
      blurTimer = null;
    }
  }

  function applyHeight(next: number): void {
    state.height = next;
    state.spacerHeight = next > 0 ? next + SPACER_EXTRA_PX : 0;
  }

  function onKeyboardHeightChange(event?: KeyboardEventLike | null): void {
    const measured = extractHeight(event);
    if (measured === null) return;
    if (measured > 0) {
      clearBlurTimer();
      applyHeight(measured);
      if (state.focusedId) {
        state.scrollTarget = '';
        state.scrollTarget = state.focusedId;
      }
    } else {
      applyHeight(0);
    }
  }

  function onFocus(anchorId: string, event?: KeyboardEventLike | null): void {
    clearBlurTimer();
    state.focusedId = anchorId;
    const measured = extractHeight(event);
    if (measured !== null && measured > 0) {
      applyHeight(measured);
    }
    state.scrollTarget = '';
    state.scrollTarget = anchorId;
  }

  function onBlur(): void {
    clearBlurTimer();
    const blurredId = state.focusedId;
    blurTimer = schedule(() => {
      blurTimer = null;
      if (state.focusedId === blurredId) {
        state.focusedId = '';
        state.scrollTarget = '';
        applyHeight(0);
      }
    }, BLUR_DEBOUNCE_MS);
  }

  function reset(): void {
    clearBlurTimer();
    state.focusedId = '';
    state.scrollTarget = '';
    applyHeight(0);
  }

  return { state, onKeyboardHeightChange, onFocus, onBlur, reset };
}
