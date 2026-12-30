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
    const task = uni.request({url, method:'POST', header, data:body, timeout:180000,
      enableChunked:true, responseType:'arraybuffer', dataType:'text',
      success(result) { resolve(result.statusCode) }, fail() { reject(Error('NETWORK')) },
    }) as UniApp.RequestTask & { onChunkReceived?: (fn: (e: { data: ArrayBuffer }) => void) => void }
    abort = () => task.abort()
    if (!task.onChunkReceived) { abort(); reject(Error('UNSUPPORTED_STREAM')); return }
    task.onChunkReceived(({data}) => {
      try { chunk(data) } catch (error) { reject(error); abort() }
    })
    // #endif
  })
  return {promise, cancel: () => abort()}
}
