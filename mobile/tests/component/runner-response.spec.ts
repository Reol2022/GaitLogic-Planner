import { beforeEach, afterEach, describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { reset, showPage, hidePage } from './lifecycle'
import RunnerMemory from '../../pages/profile/runner-memory.uvue'

const mocks=vi.hoisted(()=>({get:vi.fn(),post:vi.fn(),epoch:1}))
vi.mock('../../services/runtime',()=>({
  api:{get:(...args:unknown[])=>mocks.get(...args),post:(...args:unknown[])=>mocks.post(...args)},
  auth:{epoch:()=>mocks.epoch},requireAuth:async()=>true,
}))
const operation=(value:unknown)=>({promise:Promise.resolve(value),cancel:vi.fn()})
const state={available:true,enabled:true,items:[]}
const report={mode:'SHADOW',as_of:'2026-12-20',phase_name:'合成基础期',status:'AVAILABLE',
  suppressed_types:[],feedback_links:[],limitations:[],
  hypotheses:[{hypothesis_type:'long_run_recovery',statement:'长距离后主观疲劳上升',status:'CANDIDATE',
    sample_count:1,observation_window:{start:'2026-12-13',end:'2026-12-13'},limitations:['仅为观察。'],
    observations:[{date:'2026-12-13',direction:'SUPPORT',evidence_refs:['workout_log:42'],
      values:{fatigue_change:1},conditions:{hrv_before:null}}]}]}
let wrapper:ReturnType<typeof mount>
beforeEach(()=>{vi.clearAllMocks();mocks.epoch=1;reset({})})
afterEach(()=>{hidePage();wrapper?.unmount()})
async function click(label:string){
  const button=wrapper.findAll('button').find(x=>x.text().includes(label));expect(button).toBeTruthy()
  await button!.trigger('click');await flushPromises()
}
describe('mobile runner response shadow',()=>{
  it('keeps the observation on demand and allows only user-selected suppression',async()=>{
    let suppressed=false
    mocks.get.mockImplementation((path:string)=>operation(path.endsWith('/responses')?
      suppressed?{...report,hypotheses:[],suppressed_types:['long_run_recovery']}:report:state))
    mocks.post.mockImplementation((path:string)=>{expect(path).toBe('/runner-memory/responses/long_run_recovery/suppress');suppressed=true;return operation({})})
    wrapper=mount(RunnerMemory);await showPage();await flushPromises()
    expect(mocks.get).not.toHaveBeenCalledWith('/runner-memory/responses')
    await click('读取最新观察');expect(wrapper.text()).toContain('候选观察')
    await click('查看证据');expect(wrapper.text()).toContain('workout_log:42');expect(wrapper.text()).toContain('HRV（原口径） 未记录')
    expect(mocks.post).not.toHaveBeenCalled()
    await click('停止使用');expect(wrapper.text()).toContain('已停止使用 1 类观察')
    expect(wrapper.text()).not.toContain('workout_log:42')
  })
})
