<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/profile/runner-memory" />
  <!-- #endif -->
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen" :scroll-into-view="keyboard.state.scrollTarget"><view class="page">
    <view class="page-heading"><view class="heading-mark"/><text class="title">洛教练记忆</text></view>
    <StatePanel :loading="loading" :error="error" @retry="load"/>
    <view v-if="state && !state.available" class="card"><text class="body">当前服务未开放长期记忆。</text></view>
    <template v-if="state?.available">
      <view class="card"><text class="item-title">跨会话记忆</text><text class="muted">已确认的偏好可用于后续回答。关闭后停止新增及读取；正式课表由原业务授权确认。</text>
        <button class="secondary" :disabled="busy" @click="toggle">{{state.enabled?'关闭长期记忆':'启用长期记忆'}}</button>
      </view>
      <view v-if="state.enabled" id="memory-command-wrap" class="card"><text class="item-title">保存或纠正偏好</text>
        <textarea v-model="command" class="textarea-input" :maxlength="200" :adjust-position="false" :always-embed="true" :cursor-spacing="28" placeholder="例如：以后每周二跑质量课" @focus="keyboard.onFocus('memory-command-wrap', $event)" @blur="keyboard.onBlur" @keyboardheightchange="keyboard.onKeyboardHeightChange" />
        <button class="secondary" :disabled="busy || !command.trim()" @click="preview">预览候选</button>
        <view v-if="candidate" class="notice"><text>{{describeMemory(candidate)}}</text>
          <button class="primary" :disabled="busy" @click="propose">加入待确认</button>
          <button class="secondary" :disabled="busy" @click="candidate=null">取消</button>
        </view>
      </view>
      <view v-if="state.enabled" class="card">
        <text class="item-title">个人训练响应观察</text><text class="muted">Shadow Mode · 仅供观察与人工审阅。</text>
        <button class="secondary" :disabled="busy" @click="loadResponses">读取最新观察</button>
        <template v-if="responses">
          <text class="body">{{responses.as_of}} · {{responses.phase_name||'阶段未知'}}</text>
          <text v-if="!responses.hypotheses.length" class="muted">没有可展示的有效样本。</text>
          <view v-for="item in responses.hypotheses" :key="item.hypothesis_type" class="notice">
            <text class="item-title">{{item.statement}}</text>
            <text class="muted">{{responseStatus[item.status]||item.status}} · {{item.sample_count}} 个样本 · {{item.observation_window.start}} 至 {{item.observation_window.end}}</text>
            <text v-if="item.previous_status && item.previous_status!==item.status" class="muted">上次 {{responseStatus[item.previous_status]}}</text>
            <text v-if="describeResponseSummary(item)" class="body">{{describeResponseSummary(item)}}</text>
            <text class="body">{{item.limitations[item.limitations.length-1]}}</text>
            <button class="secondary" :disabled="busy" @click="expanded=expanded===item.hypothesis_type?'':item.hypothesis_type">查看证据</button>
            <view v-if="expanded===item.hypothesis_type"><text class="muted">{{item.limitations.join(' ')}}</text>
              <view v-for="(sample,index) in item.observations" :key="index"><text class="body">{{sample.date}} · {{responseStatus[sample.direction]}} · {{describeResponseObservation(sample)}}</text><text class="muted">来源 {{sample.evidence_refs.join('、')}}</text></view>
            </view>
            <button class="secondary" :disabled="busy" @click="suppress(item.hypothesis_type)">这项观察不准确，停止使用</button>
          </view>
          <text v-if="responses.suppressed_types.length" class="muted">已停止使用 {{responses.suppressed_types.length}} 类观察。</text>
          <text class="item-title">已确认调整的后续观察</text>
          <text v-if="!responses.feedback_links.length" class="muted">暂无已确认调整的后续观察。</text>
          <view v-for="link in responses.feedback_links" :key="link.version_ref+link.planned_workout_ref">
            <text class="body">{{link.planned_date}} · {{feedbackStatus[link.status]||link.status}} · 计划 {{link.planned_distance_km??'未知'}} km · 实际 {{link.actual_distance_km??'未记录'}} km · 次日疲劳 {{link.fatigue_next_day??'未记录'}}</text>
            <text class="muted">{{link.proposal_ref}} · {{link.version_ref}} · {{link.actual_record_ref||'暂无关联日志'}}</text>
          </view>
        </template>
      </view>
      <text class="section-title">有效记忆及待确认候选</text>
      <text v-if="!state.items.length" class="muted">暂无记忆。</text>
      <view v-for="item in state.items" :key="item.id" class="card">
        <text class="item-title">{{describeMemory(item)}}</text>
        <text class="muted">{{item.status==='active'?'你已确认':'待确认'}} · 版本 {{item.version}} · {{item.source_type==='user_turn'?'来自你的对话':'结构化输入'}}</text>
        <button v-if="item.source_ref" class="secondary" :disabled="busy" @click="showSource(item.id)">查看来源</button>
        <text v-if="sourceId===item.id" class="body">{{sourceText}}</text>
        <button v-if="item.status==='pending_confirmation' && state.enabled" class="primary" :disabled="busy" @click="decide(item.id,true)">确认</button>
        <button v-if="item.status==='pending_confirmation' && state.enabled" class="secondary" :disabled="busy" @click="decide(item.id,false)">拒绝</button>
        <button class="secondary" :disabled="busy" @click="deleteId=item.id">删除此项及版本</button>
      </view>
      <button class="secondary" :disabled="busy" @click="deleteId=0">清除全部长期记忆</button>
      <view v-if="deleteId!==null" class="notice"><text>确认删除所选记忆？训练日志与正式计划保持原状。</text><button class="primary" :disabled="busy" @click="erase">确认删除</button><button class="secondary" :disabled="busy" @click="deleteId=null">取消</button></view>
    </template>
    <view :style="{ height: keyboard.state.spacerHeight + 'px' }" />
  </view></scroll-view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import {ref} from 'vue'
import {onShow,onHide,onUnload} from '@dcloudio/uni-app'
import {api,auth,requireAuth} from '../../services/runtime'
import {PageScope} from '../../services/page-scope'
import {useTheme, themeStyle} from '../../services/theme'
import {useKeyboardAvoidance} from '../../services/keyboard'
import StatePanel from '../../components/common/StatePanel.vue'
import {describeMemory,type MemoryCandidate,type MemoryRow,feedbackStatus,responseStatus,describeResponseObservation,describeResponseSummary,type PersonalResponseReport} from '../../utils/runnerMemory'
interface MemoryState {available:boolean;enabled:boolean;items:MemoryRow[]}
const scope=new PageScope(()=>auth.epoch()), themeClass=useTheme(), keyboard=useKeyboardAvoidance()
const state=ref<MemoryState|null>(null),loading=ref(false),busy=ref(false),error=ref('')
const command=ref(''),candidate=ref<MemoryCandidate|null>(null),deleteId=ref<number|null>(null),sourceId=ref<number|null>(null),sourceText=ref('')
const root='/runner-memory'
const responses=ref<PersonalResponseReport|null>(null),expanded=ref('')
async function load():Promise<void>{const version=scope.begin();loading.value=true;error.value='';sourceId.value=null;sourceText.value=''
  try{if(!await requireAuth()||!scope.current(version))return;const result=await scope.wait(api.get<MemoryState>(root));if(scope.current(version))state.value=result}
  catch{if(scope.current(version))error.value='记忆暂不可读取。'}
  finally{if(scope.current(version))loading.value=false}
}
async function action(run:(version:number)=>Promise<void>,refresh=true):Promise<void>{if(busy.value)return
  const version=scope.begin();busy.value=true;error.value=''
  try{if(!await requireAuth()||!scope.current(version))return;await run(version);if(scope.current(version)&&refresh){const result=await scope.wait(api.get<MemoryState>(root));if(scope.current(version))state.value=result}}
  catch{if(scope.current(version))error.value='操作未完成，请刷新后核对。'}finally{if(scope.current(version))busy.value=false}
}
function toggle(){if(state.value)void action(async()=>{await scope.wait(api.put(root+'/setting',{enabled:!state.value?.enabled}));responses.value=null;expanded.value=''})}
function loadResponses(){void action(async version=>{const result=await scope.wait(api.get<PersonalResponseReport>(root+'/responses'));if(scope.current(version))responses.value=result},false)}
function suppress(kind:string){void action(async version=>{await scope.wait(api.post(root+'/responses/'+kind+'/suppress'));const result=await scope.wait(api.get<PersonalResponseReport>(root+'/responses'));if(scope.current(version)){responses.value=result;expanded.value=''}})}
function preview(){void action(async version=>{const result=await scope.wait(api.post<MemoryCandidate|null>(root+'/extract',{message:command.value.trim()}));if(scope.current(version)){candidate.value=result;if(!result)error.value='未识别可保存的明确偏好。'}},false)}
function propose(){const value=candidate.value;if(!value)return;void action(async version=>{await scope.wait(api.post(root,value));if(scope.current(version)){candidate.value=null;command.value=''}})}
function decide(id:number,accept:boolean){void action(async()=>{await scope.wait(api.post(root+'/'+id+(accept?'/confirm':'/reject')))})}
function showSource(id:number){void action(async version=>{const result=await scope.wait(api.get<{message?:string|null}>(root+'/'+id+'/source'));if(scope.current(version)){sourceId.value=id;sourceText.value=result.message??'原始消息已不可用。'}},false)}
function erase(){const id=deleteId.value;if(id===null)return;void action(async version=>{await scope.wait(api.delete(id===0?root:root+'/'+id));if(scope.current(version)){deleteId.value=null;sourceId.value=null;sourceText.value='';responses.value=null;expanded.value=''}})}
function hide(){keyboard.reset();scope.stop();state.value=null;responses.value=null;expanded.value='';command.value='';candidate.value=null;sourceId.value=null;sourceText.value='';deleteId.value=null;loading.value=false;busy.value=false}
onShow(()=>{void load()});onHide(hide);onUnload(hide)
</script>
<style></style>
