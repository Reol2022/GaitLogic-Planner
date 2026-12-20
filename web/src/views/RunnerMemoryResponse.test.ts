import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import RunnerMemoryView from './RunnerMemoryView.vue'

const mocks=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}))
vi.mock('@/api/request',()=>({default:{get:mocks.get,post:mocks.post}}))
const state={available:true,enabled:true,items:[],profile:{current_cycle:null}}
const report={mode:'SHADOW',as_of:'2026-12-20',phase_name:'合成基础期',status:'AVAILABLE',
  suppressed_types:[],feedback_links:[],limitations:['观察与训练处方分离。'],
  hypotheses:[{hypothesis_type:'long_run_recovery',statement:'长距离后主观疲劳上升',status:'CANDIDATE',
    sample_count:1,observation_window:{start:'2026-12-13',end:'2026-12-13'},limitations:['仅为合成观察。'],
    observations:[{date:'2026-12-13',direction:'SUPPORT',evidence_refs:['workout_log:42','daily_recovery_checkin:43'],
      values:{fatigue_before:2,fatigue_after:3},conditions:{hrv_before:null,sleep_after_minutes:null}}]}]}
describe('runner response shadow interaction',()=>{
  beforeEach(()=>vi.clearAllMocks())
  it('loads on request, shows actual evidence and suppresses only the selected observation',async()=>{
    let suppressed=false
    mocks.get.mockImplementation(async (path:string)=>{
      if(path.endsWith('/responses')) return suppressed?{...report,hypotheses:[],suppressed_types:['long_run_recovery']}:report
      if(path.endsWith('/insights'))return {training_windows:[],experiences:[],observation:null,configured_pace:null}
      return state
    })
    mocks.post.mockImplementation(async(path:string)=>{
      expect(path).toBe('/runner-memory/responses/long_run_recovery/suppress')
      suppressed=true
    })
    const wrapper=mount(RunnerMemoryView,{global:{stubs:{PageHeader:true,RouterLink:true}}})
    await flushPromises()
    expect(mocks.get).not.toHaveBeenCalledWith('/runner-memory/responses')
    await wrapper.findAll('button').find(x=>x.text()==='读取最新观察')!.trigger('click');await flushPromises()
    expect(wrapper.text()).toContain('候选观察');expect(wrapper.text()).toContain('workout_log:42')
    expect(wrapper.text()).toContain('HRV（原口径） 未记录')
    expect(mocks.post).not.toHaveBeenCalled()
    await wrapper.findAll('button').find(x=>x.text().includes('停止使用'))!.trigger('click');await flushPromises()
    expect(wrapper.text()).toContain('已停止使用 1 类观察')
    expect(wrapper.text()).not.toContain('workout_log:42')
    wrapper.unmount()
  })
})
