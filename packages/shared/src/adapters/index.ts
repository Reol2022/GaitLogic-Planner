/**
 * Lightweight platform adapter contracts reserved for Web, Capacitor App (Android/iOS),
 * and future native WeChat Mini-Program. Intentionally minimal — no speculative abstractions.
 */

export interface StorageAdapter {
  getItem(key: string): string | null | Promise<string | null>
  setItem(key: string, value: string): void | Promise<void>
  removeItem(key: string): void | Promise<void>
}

export interface HttpRequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  headers?: Record<string, string>
  body?: unknown
  signal?: AbortSignal
  timeoutMs?: number
}

export interface HttpTransportAdapter {
  request<T>(path: string, options?: HttpRequestOptions): Promise<T>
  supportsStreaming(): boolean
}

export interface FilePickerAdapter {
  pickDocument(acceptExtensions: string[], maxBytes: number): Promise<{
    name: string
    size: number
    mimeType?: string
    raw: unknown
  } | null>
}

export interface NotificationAdapter {
  showToast(message: string, level?: 'info' | 'success' | 'warning' | 'error'): void
}

export interface DeviceCapabilityAdapter {
  platform: 'web' | 'capacitor-ios' | 'capacitor-android' | 'mp-weixin'
  getSafeAreaInsets(): { top: number; bottom: number; left: number; right: number }
  supportsBackdropFilter(): boolean
  supportsSvgFilterRefraction(): boolean
  copyText(text: string): Promise<boolean>
}
