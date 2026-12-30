import type { RequestOperation } from './types'

export interface StreamRequest {
  url: string
  token: string
  body: object
  chunk: (data: ArrayBuffer) => void
}
export type StreamAdapter = (request: StreamRequest) => RequestOperation<number>

export function supportsStreaming(): boolean {
  // #ifdef H5
  if (typeof window !== 'undefined') {
    return typeof fetch === 'function' && typeof AbortController !== 'undefined'
      && typeof ReadableStream !== 'undefined' && typeof Response !== 'undefined' && 'body' in Response.prototype
  }
  // #endif
  // #ifdef MP-WEIXIN
  return uni.canIUse('RequestTask.onChunkReceived')
  // #endif
  return false
}

export const openStream: StreamAdapter = ({url, token, body, chunk}) => {
  const header = { Authorization: 'Bearer ' + token, Accept: 'text/event-stream', 'Content-Type': 'application/json' }
  let abort = () => {}
  const promise = new Promise<number>((resolve, reject) => {
    // #ifdef H5
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 180000)
    abort = () => controller.abort()
    async function consume() {
      const response = await fetch(url, {method:'POST', redirect:'error', headers:header, body:JSON.stringify(body), signal:controller.signal})
      if (!response.ok) return response.status
      if (!response.body || !response.headers.get('content-type')?.includes('text/event-stream')) throw Error('INVALID_STREAM')
      const reader = response.body.getReader()
      try {
        for (;;) {
          const part = await reader.read()
          if (part.done) return response.status
          chunk(part.value.slice().buffer)
        }
      } finally { await reader.cancel().catch(() => {}); reader.releaseLock() }
    }
    consume().then(resolve, reject).finally(() => clearTimeout(timer))
    // #endif
    // #ifdef MP-WEIXIN
    let receivedChunk = false
    let settled = false
    const toArrayBuffer = (input: unknown): ArrayBuffer | null => {
      if (input instanceof ArrayBuffer) return input
      if (ArrayBuffer.isView(input)) {
        const copy = new Uint8Array(input.byteLength)
        copy.set(new Uint8Array(input.buffer, input.byteOffset, input.byteLength))
        return copy.buffer
      }
      if (typeof input === 'string' && input.length > 0) {
        if (typeof TextEncoder !== 'undefined') return new TextEncoder().encode(input).buffer
        const bytes: number[] = []
        for (let i = 0; i < input.length; i++) {
          let code = input.charCodeAt(i)
          if (code < 0x80) bytes.push(code)
          else if (code < 0x800) bytes.push(0xc0 | (code >> 6), 0x80 | (code & 0x3f))
          else if (code >= 0xd800 && code <= 0xdbff && i + 1 < input.length) {
            const next = input.charCodeAt(++i)
            code = 0x10000 + (((code - 0xd800) << 10) | (next - 0xdc00))
            bytes.push(0xf0 | (code >> 18), 0x80 | ((code >> 12) & 0x3f), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f))
          } else {
            bytes.push(0xe0 | (code >> 12), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f))
          }
        }
        return new Uint8Array(bytes).buffer
      }
      return null
    }
    const finishResolve = (code: number) => { if (!settled) { settled = true; resolve(code) } }
    const finishReject = (err: unknown) => { if (!settled) { settled = true; reject(err) } }
    const task = uni.request({url, method:'POST', header, data:body, timeout:180000,
      enableChunked:true, responseType:'arraybuffer', dataType:'text',
      success(result) {
        // Defer one tick so any final onChunkReceived frame in the same turn runs first.
        setTimeout(() => {
          if (settled) return
          if (!receivedChunk && result.data) {
            const buf = toArrayBuffer(result.data)
            if (buf && buf.byteLength > 0) {
              try { receivedChunk = true; chunk(buf) } catch (error) { finishReject(error); return }
            }
          }
          finishResolve(result.statusCode)
        }, 0)
      },
      fail(err) {
        const msg = typeof (err as { errMsg?: string } | undefined)?.errMsg === 'string' ? (err as { errMsg: string }).errMsg : ''
        finishReject(Error(/timeout/i.test(msg) ? 'TIMEOUT' : 'NETWORK'))
      },
    }) as UniApp.RequestTask & { onChunkReceived?: (fn: (e: { data: ArrayBuffer | string }) => void) => void }
    abort = () => task.abort()
    if (!task.onChunkReceived) { abort(); finishReject(Error('UNSUPPORTED_STREAM')); return }
    task.onChunkReceived(({data}) => {
      if (settled) return
      const buf = toArrayBuffer(data)
      if (!buf) return
      receivedChunk = true
      try { chunk(buf) } catch (error) { finishReject(error); abort() }
    })
    // #endif
  })
  return {promise, cancel: () => abort()}
}
