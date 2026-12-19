import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import CoachStructuredResponse from './CoachStructuredResponse.vue';
import CoachTermText from './CoachTermText.vue';
import { termParts, visibleBlocks, visibleActions, type TermAnnotation, type CoachPresentation } from '../../../../mobile/utils/coachPresentation';

const term:TermAnnotation={term_id:'vdot',name_zh:'VDOT',name_en:'VDOT',aliases:['VDOT'],category:'能力',definition:'估计值',applicability:'近期表现',common_misconceptions:'不是实验室值',source_ids:['synthetic'],version:'1',status:'active'};
const p:CoachPresentation={schema_version:'1.0',term_annotations:[term],suggested_questions:[{id:'q',question:'查看 2026-12-19 的训练'}],actions:[],blocks:[
  {id:'card',type:'metric_card',title:'真实统计',evidence_ref:'e',source_kind:'training_record',source_label:'训练记录',rows:[{label:'总计',metrics:[{label:'距离',value:8,unit:'km'}]}]},
  {id:'bad',type:'script',title:'恶意',evidence_ref:'e',source_kind:'training_record',source_label:'x',rows:[]}
]};
describe('controlled presentation',()=>{
  it('renders validated cards and emits one explicit followup only',async()=>{
    const wrapper=mount(CoachStructuredResponse,{props:{presentation:p}});
    expect(wrapper.text()).toContain('8 km');expect(wrapper.text()).not.toContain('恶意');
    await wrapper.get('button').trigger('click');expect(wrapper.emitted('question')?.[0][0]).toEqual(p.suggested_questions[0]);
    await wrapper.setProps({disabled:true});expect(wrapper.get('button').attributes('disabled')).toBeDefined();
  });
  it('annotates only safe text and declines unexpected versions',()=>{
    expect(termParts('VDOT `VDOT` [VDOT](https://example.org) XVDOT', [term]).filter(x=>x.term)).toHaveLength(1);
    expect(visibleBlocks({...p,schema_version:'2.0'})).toEqual([]);
    expect(visibleActions({...p,actions:[{type:'open_adaptive_proposal',proposal_id:-1},{type:'write_any',proposal_id:2} as any]})).toEqual([]);
  });
  it('opens an explicit term explanation',async()=>{
    const wrapper=mount(CoachTermText,{props:{text:'VDOT',terms:[term]},global:{stubs:{ElDialog:{template:'<div><slot/></div>'}}}});
    await wrapper.get('button').trigger('click');expect(wrapper.text()).toContain('估计值');
  });
});
