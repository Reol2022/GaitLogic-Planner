import { beforeEach, describe, expect, it, vi } from 'vitest'
import { confirmMemory, describeMemory, previewMemory } from './runnerMemory'

const mocks = vi.hoisted(() => ({ post: vi.fn(), get: vi.fn(), delete: vi.fn() }))
vi.mock('@/api/request', () => ({ default: mocks }))
const goal = { kind: 'GOAL_RESULT', value: 'HM:70', valid_until: null }

describe('memory confirmation client', () => {
  beforeEach(() => vi.resetAllMocks())

  it('preview uses only the read-only extraction endpoint', async () => {
    mocks.post.mockResolvedValue(goal)
    expect(await previewMemory('以后目标改成半马70分钟')).toEqual(goal)
    expect(mocks.post).toHaveBeenCalledTimes(1)
    expect(mocks.post.mock.calls[0]?.[0]).toBe('/runner-memory/extract')
  })
  it('explicit confirmation confirms only the pending row returned by the server', async () => {
    mocks.post.mockResolvedValueOnce({ id: 77, status: 'pending_confirmation' }).mockResolvedValueOnce({})
    await confirmMemory(goal)
    expect(mocks.post.mock.calls.map(call => call[0])).toEqual(['/runner-memory', '/runner-memory/77/confirm'])
    expect(describeMemory(goal)).toContain('候选')
  })
  it('does not repeat confirmation for an already-active duplicate', async () => {
    mocks.post.mockResolvedValue({ id: 77, status: 'active' })
    await confirmMemory(goal)
    expect(mocks.post).toHaveBeenCalledTimes(1)
  })
})
