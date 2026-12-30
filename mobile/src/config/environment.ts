export const buildEnvironment = import.meta.env.MODE
const key = 'gaitlogic.unified.' + buildEnvironment + '.api.v1'
export function validateBaseUrl(raw: string) {
  const value = raw.trim().replace(/\/+$/, '')
  if (!/^https:\/\/[a-z0-9.-]+(?::\d+)?\/api$/i.test(value) || value.includes('example.invalid')) {
    throw new Error('请配置可信的 HTTPS API 地址')
  }
  return value
}
export function getApiBaseUrl(): string {
  const custom = uni.getStorageSync(key)
  if (custom && typeof custom === 'string') {
    try { return validateBaseUrl(custom) } catch { return '' }
  }
  if (import.meta.env.VITE_API_BASE) return validateBaseUrl(import.meta.env.VITE_API_BASE)
  // #ifdef H5
  if (location.protocol === 'https:') return location.origin + '/api'
  // #endif
  return ''
}
export function setApiBaseUrl(url: string) { uni.setStorageSync(key, validateBaseUrl(url)) }
