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
    if (!current()) throw Error('STALE')
    if (status === 401) identity.invalidate()
    parser.finish()
    if (status !== 200 || !result) throw Error('INCOMPLETE')
    return result
  }).catch(() => { throw new ApiError('STREAM_FAILED','连接已中断，请核对本轮状态。') })
  return { promise, cancel() { aborted = true; request.cancel() } }
}
