import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { hidePage, reset, showPage } from './lifecycle'
import Page from '../../pages/profile/mcp-plan-write.uvue'
import Calendar from '../../components/training/PlanCalendar.uvue'

const { get, put, post } = vi.hoisted(() => ({ get: vi.fn(), put: vi.fn(), post: vi.fn() }))
vi.mock('../../services/runtime', () => ({ api: { get, put, post }, auth: { epoch: () => 1 }, requireAuth: async () => true }))
vi.mock('../../services/theme', () => ({ useTheme: () => 'theme-light' }))
const path = '/training-plan-write'
const policy = { mode: 'REQUIRE_APPROVAL', direct_write_enabled: true }
const task = (value: unknown) => ({ promise: Promise.resolve(value), cancel: vi.fn() })
const entry = (index: number, title: string) => ({
  operation: { date: '2026-12-03', session_index: index, operation: 'UPDATE' },
  before: { planned_content: '旧计划' },
  after: { planned_content: title, planned_distance_km: null, target_pace_text: '3:20–3:22/km' },
})
const proposal = { proposal_ref: 'synthetic-ref', content_hash: 'a'.repeat(64), state: 'PENDING', result: null,
  preview: { entries: [entry(1, '上午：3×2000m'), entry(2, '下午：15×400m')] } }
beforeEach(() => {
  reset(); vi.resetAllMocks()
  get.mockImplementation((url: string) => task(url.endsWith('/policy') ? policy : [proposal]))
})

it.each([
  { version: 4, entries: [{ operation: 'CREATE_CYCLE', ref: '@example', before: null, after: { name: '合成周期' } }] },
  { version: 2, library_preview: { operation: 'SCHEDULE_TEMPLATE' }, entries: [entry(1, '不能按旧契约确认')] },
])('keeps unsupported proposal formats read-only without rendering a misleading preview', async preview => {
  get.mockImplementation((url: string) => task(url.endsWith('/policy') ? policy : [{ ...proposal, preview }]))
  const page = mount(Page); await showPage(); await flushPromises()
  expect(page.text()).toContain('待确认 · Web 提案')
  expect(page.text()).toContain('请到 GaitLogic 网页查看完整差异并处理')
  expect(page.text()).not.toContain('0 堂课')
  expect(page.findAll('button').some(item => ['确认提案', '拒绝提案'].includes(item.text()))).toBe(false)
  expect(post).not.toHaveBeenCalled()
  page.unmount()
})

it('shows both sessions and requires an explicit confirmation before rejection or approval', async () => {
  const page = mount(Page); await showPage(); await flushPromises()
  expect(page.text()).toContain('上午：3×2000m')
  expect(page.text()).toContain('下午：15×400m')
  expect(page.text()).toContain('旧计划')
  await page.findAll('button').find(item => item.text() === '确认提案')!.trigger('click')
  expect(post).not.toHaveBeenCalled()
  post.mockReturnValueOnce(task({ ...proposal, state: 'APPROVED' }))
  await page.findAll('button').find(item => item.text() === '继续')!.trigger('click'); await flushPromises()
  expect(post).toHaveBeenCalledWith(path + '/proposals/synthetic-ref/approve', { content_hash: proposal.content_hash })
  expect(page.text()).toContain('已确认，待执行')
  await page.findAll('button').find(item => item.text() === '拒绝提案')!.trigger('click')
  post.mockReturnValueOnce(task({ ...proposal, state: 'REJECTED' }))
  await page.findAll('button').find(item => item.text() === '继续')!.trigger('click'); await flushPromises()
  expect(post).toHaveBeenCalledWith(path + '/proposals/synthetic-ref/reject', { content_hash: proposal.content_hash })
  expect(page.text()).toContain('已拒绝')
  hidePage(); await flushPromises()
  expect(page.text()).not.toContain('旧计划')
  page.unmount()
})

it('renders the calendar sessions in order with independent workout log entry points', async () => {
  const calendar = mount(Calendar, { props: { month: '2026-12', asOf: '2026-12-03',
    days: [{ date: '2026-12-03', planned_workout_id: 101, planned_content: '旧日摘要',
      planned_distance_km: null, main_type: 'interval_speed', sessions: [
        { session_index: 2, planned_workout_id: 102, planned_content: '下午短间歇', planned_distance_km: null, target_pace_text: '3:15–3:20/km' },
        { session_index: 1, planned_workout_id: 101, planned_content: '上午长间歇', planned_distance_km: null, target_pace_text: '3:20–3:22/km' },
      ] }] } })
  const sessions = calendar.findAll('.calendar-session')
  expect(sessions).toHaveLength(2)
  expect(sessions[0].text()).toContain('上午长间歇')
  expect(sessions[1].text()).toContain('下午短间歇')
  expect(calendar.text()).not.toContain('旧日摘要')
  expect(calendar.text()).toContain('第 1 堂实际记录')
  await sessions[0].get('button').trigger('click')
  await sessions[1].get('button').trigger('click')
  expect(calendar.emitted('editLog')).toEqual([[101], [102]])
  calendar.unmount()
})

it('does not enable direct writes before the owner confirms, and allows disabling them', async () => {
  const page = mount(Page); await showPage(); await flushPromises()
  await page.findAll('button').find(item => item.text() === '允许已授权客户端直接写入')!.trigger('click')
  expect(put).not.toHaveBeenCalled()
  put.mockReturnValueOnce(task({ ...policy, mode: 'DIRECT_WRITE' }))
  await page.findAll('button').find(item => item.text() === '确认开启直接写入')!.trigger('click'); await flushPromises()
  expect(put).toHaveBeenCalledWith(path + '/policy', { mode: 'DIRECT_WRITE', confirm_direct_write: true })
  put.mockReturnValueOnce(task({ ...policy, mode: 'DISABLED' }))
  await page.findAll('button').find(item => item.text() === '禁止 AI 写入')!.trigger('click'); await flushPromises()
  expect(put).toHaveBeenLastCalledWith(path + '/policy', { mode: 'DISABLED', confirm_direct_write: false })
  expect(page.findAll('button').some(item => item.text() === '确认提案')).toBe(false)
  page.unmount()
})
