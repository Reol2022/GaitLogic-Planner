import type { StreamAdapter } from '../../adapters/transport/stream'
import type { IdentityPort } from '../api/client'
import { ApiError } from '../api/client'
import type { MessageResult, Progress } from '../../types/contracts'
import type { FollowUpRef } from '../../utils/coachPresentation'
import { SseProbe } from './stream-parser'

export function streamTurn(open: StreamAdapter, identity: IdentityPort, base: string,
    id: string, message: string, turn: string, progress: (p: Progress) => void,
    preview: (text: string) => void, followUp?: FollowUpRef) {
  const token = identity.token(), epoch = identity.epoch()
  if (!token || !/^https:\/\/[a-z0-9.-]+(?::\d+)?\/api$/i.test(base) || !id || id.includes('..')) {
    throw new ApiError('CONFIG_REQUIRED','请检查服务地址与登录状态')
  }
  const parser = new SseProbe()
  let result: MessageResult | undefined, sequence = 0, aborted = false
  const current = () => !aborted && identity.epoch() === epoch && token === identity.token()
  const request = open({
    url: base + '/coach/conversations/' + encodeURIComponent(id) + '/stream', token,
    body: { message, client_turn_id:turn, ...(followUp ? { follow_up:followUp } : {}) },
    chunk(data) {
      if (!current()) return
      for (const event of parser.push(data)) {
        if (result) throw Error('DUPLICATE_END')
        const value = JSON.parse(event.data)
        if (event.type === 'stage' && typeof value.stage === 'string') {
          progress({stage:value.stage, terminal:false, sequence:++sequence, summary:Array.isArray(value.summary) ? value.summary : []})
        } else if (event.type === 'answer' || event.type === 'final' || event.type === 'cancelled') {
          if (value.conversation_id !== id) throw Error('WRONG_CONVERSATION')
          if (event.type === 'answer') {
            if (typeof value.content === 'string') preview(value.content)
          } else {
            if (typeof value.status !== 'string' || typeof value.message_id !== 'string') throw Error('INVALID_RESULT')
            result = value
          }
        } else if (event.type === 'error') throw Error('STREAM_FAILED')
      }
    },
  })
  const promise = request.promise.then(status => {
    if (!current()) throw new ApiError('CANCELLED', '请求已取消')
    if (status === 401) {
      identity.invalidate()
      throw new ApiError('UNAUTHENTICATED', '登录已失效，请重新登录。', 401)
    }
    if (status === 409) throw new ApiError('HTTP_409', '当前对话正在生成回复，请等待或核对状态。', 409)
    if (status === 429) throw new ApiError('HTTP_429', '请求过于频繁，请稍后再试。', 429)
    if (status === 400 || status === 422) throw new ApiError(`HTTP_${status}`, '请求内容不符合要求，请检查后重试。', status)
    if (status === 403) throw new ApiError('HTTP_403', '当前账号暂未开放该教练能力。', 403)
    if (status === 503) throw new ApiError('HTTP_503', 'AI 教练服务暂不可用，请稍后重试。', 503)
    if (status !== 200) throw new ApiError(`HTTP_${status}`, '服务连接异常，请核对本轮状态。', status)
    parser.finish()
    if (!result) throw new ApiError('STREAM_FAILED', '连接已中断，请核对本轮状态。', 200)
    return result
  }).catch((err: unknown) => {
    if (err instanceof ApiError) throw err
    if (err instanceof Error && err.message === 'TIMEOUT') {
      throw new ApiError('TIMEOUT', '等待响应超时；服务端可能仍在处理，请核对本轮状态。')
    }
    throw new ApiError('STREAM_FAILED', '连接已中断，请核对本轮状态。')
  })
  return { promise, cancel() { aborted = true; request.cancel() } }
}
