export interface ParsedDuration {
  seconds: number | null
  normalized: string
  label: string
  error: string
}

function pad2(n: number): string {
  return String(n).padStart(2, '0')
}

export function formatSecondsToHms(seconds: number): string {
  const safe = Math.max(0, Math.round(seconds))
  const h = Math.floor(safe / 3600)
  const m = Math.floor((safe % 3600) / 60)
  const s = safe % 60
  return [h, m, s].map(pad2).join(':')
}

export function formatSecondsToLabel(seconds: number): string {
  const safe = Math.max(0, Math.round(seconds))
  const h = Math.floor(safe / 3600)
  const m = Math.floor((safe % 3600) / 60)
  const s = safe % 60
  const parts: string[] = []
  if (h > 0) parts.push(`${h} 小时`)
  if (m > 0 || h > 0) parts.push(`${pad2(m)} 分`)
  if (s > 0 || parts.length === 0) parts.push(`${pad2(s)} 秒`)
  return parts.join(' ')
}

export function formatSecondsToInput(seconds?: number | null): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds <= 0) return ''
  const safe = Math.round(seconds)
  const h = Math.floor(safe / 3600)
  const m = Math.floor((safe % 3600) / 60)
  const s = safe % 60
  if (h > 0) return `${h}:${pad2(m)}:${pad2(s)}`
  return `${pad2(m)}:${pad2(s)}`
}

function buildResult(totalSeconds: number): ParsedDuration {
  if (!Number.isFinite(totalSeconds) || totalSeconds < 0) {
    return { seconds: null, normalized: '', label: '', error: '请输入有效的正数时长' }
  }
  const rounded = Math.round(totalSeconds)
  if (rounded >= 24 * 3600) {
    return { seconds: null, normalized: '', label: '', error: '时长超出 24 小时范围，请检查输入' }
  }
  return {
    seconds: rounded,
    normalized: formatSecondsToHms(rounded),
    label: formatSecondsToLabel(rounded),
    error: '',
  }
}

/**
 * Postel-friendly running duration parser.
 * Supports: HH:mm:ss, H:mm:ss, mm:ss, full-width colon, Chinese (1小时45分30秒 / 32分02秒 / 45分),
 * shorthand (1h45m / 45m / 32m02s), apostrophe (32'02"), dot (32.02), compact digits (3202 / 014530),
 * and plain integer minutes (45 -> 45 min).
 */
export function parseFlexibleDuration(
  raw: string,
  options?: { preferHours?: boolean },
): ParsedDuration {
  const trimmed = String(raw ?? '').trim()
  if (!trimmed) {
    return { seconds: null, normalized: '', label: '', error: '' }
  }
  if (trimmed.startsWith('-')) {
    return { seconds: null, normalized: '', label: '', error: '时长不能为负数' }
  }

  // Normalize full-width separators and apostrophes
  const normalizedInput = trimmed
    .replace(/：/g, ':')
    .replace(/[′’‘']/g, ':')
    .replace(/[″”"]/g, '')
    .replace(/\s+/g, '')
    .toLowerCase()

  // 1. Chinese / h-m-s shorthand (e.g. 1小时45分30秒, 32分02秒, 1h45m, 45m, 90s)
  const unitMatch = normalizedInput.match(
    /^(?:(\d+)(?:小时|时|h))?(?:(\d+)(?:分钟|分|m|min))?(?:(\d+)(?:秒钟|秒|s|sec))?$/,
  )
  if (unitMatch && (unitMatch[1] || unitMatch[2] || unitMatch[3])) {
    const h = Number(unitMatch[1] || 0)
    const m = Number(unitMatch[2] || 0)
    const s = Number(unitMatch[3] || 0)
    if (m >= 60 && h > 0) {
      return { seconds: null, normalized: '', label: '', error: '分钟数应小于 60' }
    }
    if (s >= 60 && (h > 0 || m > 0)) {
      return { seconds: null, normalized: '', label: '', error: '秒数应小于 60' }
    }
    return buildResult(h * 3600 + m * 60 + s)
  }

  // 2. Colon-separated: HH:mm:ss or mm:ss
  if (normalizedInput.includes(':')) {
    const parts = normalizedInput.split(':')
    if (parts.some((p) => p === '' || !/^\d+$/.test(p))) {
      return { seconds: null, normalized: '', label: '', error: '格式无法识别，示例：32:02 或 1:45:00' }
    }
    if (parts.length === 2) {
      const first = Number(parts[0])
      const second = Number(parts[1])
      if (second >= 60) {
        return { seconds: null, normalized: '', label: '', error: '秒数应小于 60，例如 32:02' }
      }
      if (options?.preferHours) {
        return buildResult(first * 3600 + second * 60)
      }
      return buildResult(first * 60 + second)
    }
    if (parts.length === 3) {
      const h = Number(parts[0])
      const m = Number(parts[1])
      const s = Number(parts[2])
      if (m >= 60 || s >= 60) {
        return { seconds: null, normalized: '', label: '', error: '分钟和秒数应小于 60，例如 01:45:00' }
      }
      return buildResult(h * 3600 + m * 60 + s)
    }
    return { seconds: null, normalized: '', label: '', error: '格式无法识别，示例：32:02 或 1:45:00' }
  }

  // 3. Dot notation: 32.02 (treated as mm:ss if 2 fractional digits <= 59) or decimal minutes (e.g. 45.5)
  const dotMatch = normalizedInput.match(/^(\d+)\.(\d+)$/)
  if (dotMatch) {
    const intPart = Number(dotMatch[1])
    const fracStr = dotMatch[2]
    const fracNum = Number(fracStr)
    if (fracStr.length === 2 && fracNum < 60) {
      return buildResult(intPart * 60 + fracNum)
    }
    return buildResult(Math.round(Number(normalizedInput) * 60))
  }

  // 4. Compact digits or plain minutes
  if (/^\d+$/.test(normalizedInput)) {
    const len = normalizedInput.length
    if (len === 6) {
      const h = Number(normalizedInput.slice(0, 2))
      const m = Number(normalizedInput.slice(2, 4))
      const s = Number(normalizedInput.slice(4, 6))
      if (m >= 60 || s >= 60) {
        return { seconds: null, normalized: '', label: '', error: '分钟和秒数应小于 60，例如 014530' }
      }
      return buildResult(h * 3600 + m * 60 + s)
    }
    if (len === 4) {
      const m = Number(normalizedInput.slice(0, 2))
      const s = Number(normalizedInput.slice(2, 4))
      if (s < 60) {
        return buildResult(m * 60 + s)
      }
      return { seconds: null, normalized: '', label: '', error: '秒数应小于 60，例如 3202 表示 32:02' }
    }
    if (len <= 3) {
      const minutes = Number(normalizedInput)
      return buildResult(minutes * 60)
    }
  }

  return { seconds: null, normalized: '', label: '', error: '格式无法识别，支持 32:02、1:45:00、45分 或 3202' }
}
