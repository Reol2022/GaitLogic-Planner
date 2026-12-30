<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/coach/index" />
  <!-- #endif -->
  <scroll-view scroll-y class="screen" :class="themeClass" :style="themeStyle">
    <view class="page">
      <text class="title">Gilo 复盘与课表授权</text>
      <StatePanel :error="error" :loading="loading" @retry="load" />
      <view v-if="notice" :class="['notice', { 'just-confirmed': confirmedPulse }]"><text class="notice-text" role="status">{{ notice }}</text></view>
      <text v-for="row in written" :key="row.workout_id" class="body">{{ row.date }} 第 {{ row.session_index }} 堂 · {{ row.title }}</text>
      <template v-if="settings">
        <text v-if="!settings.reviews_available && !settings.plan_actions_available" class="muted">当前账号暂未开放自动复盘和课表操作。</text>
        <view class="card spaced" v-if="settings.reviews_available">
          <button class="secondary" :disabled="busy" @click="saveReview">{{ settings.review_enabled ? '关闭跑后小结' : '开启同步后跑步小结' }}</button>
        </view>
        <view class="card spaced" v-if="settings.plan_actions_available">
          <text class="item-title">当前授权 · {{ modeLabel[settings.plan_mode] }}</text>
          <text class="muted" v-if="settings.through_date">截至 {{ settings.through_date }}</text>
          <FieldPicker :range="modeLabels" :value="modes.indexOf(mode)" :disabled="busy" label="授权模式" @change="mode=modes[Number($event.detail.value)]; consent=false">
            <view class="input">{{ modeLabel[mode] }} ›</view>
          </FieldPicker>
          <view v-if="mode !== 'DISABLED'">
            <text class="field-label">最晚训练日期（授权有效期最长 7 天）</text>
            <FieldPicker mode="date" :value="through" :disabled="busy" label="截止日期" @change="through=$event.detail.value; consent=false"><view class="input">{{ through || '选择日期' }}</view></FieldPicker>
            <button class="secondary" :disabled="busy" @click="createAllowed=!createAllowed;consent=false">{{ createAllowed ? '✓ ' : '' }}允许新增</button>
            <button class="secondary" :disabled="busy" @click="updateAllowed=!updateAllowed;consent=false">{{ updateAllowed ? '✓ ' : '' }}允许替换</button>
            <text v-if="mode==='DIRECT_WRITE'" class="notice-text">限单堂轻松跑、恢复跑（最多 15 公里）或休息。预览有效期 15 分钟。</text>
            <button class="secondary" :disabled="busy" @click="consent=!consent">{{ consent ? '✓ 已确认' : '确认' }}仅授权当前周期及以上范围</button>
          </view>
          <button class="primary" :disabled="busy || (mode!=='DISABLED' && !consent)" @click="saveGrant">{{ mode==='DISABLED'?'撤销课表授权':'保存授权' }}</button>
        </view>
        <view v-if="settings.plan_actions_available && settings.plan_mode!=='DISABLED' && !preview" class="card">
          <text class="item-title">准备课表变更</text>
          <input class="input spaced" v-model="command" placeholder="输入含日期和堂次的指令" :maxlength="160" :disabled="busy" />
          <button class="secondary" :disabled="busy || !command.trim() || pending.length>=settings.max_operations" @click="parseCommand">解析指令并加入变更</button>
          <text class="field-label">或按日期编辑</text>
          <FieldPicker mode="date" :disabled="busy" :value="day" label="训练日期" @change="day=$event.detail.value;readTargets()"><view class="input">{{day||'选择训练日期'}}</view></FieldPicker>
          <FieldPicker :range="targetNames" :disabled="busy" :value="targets.findIndex(t=>String(t.workout_id)===target)+1" label="训练目标" @change="chooseTarget($event.detail.value)"><view class="input">{{ targetTitle }}</view></FieldPicker>
          <input v-if="!target" class="input spaced" type="number" v-model.number="slot" :disabled="busy" placeholder="第几堂"/>
          <input class="input spaced" v-model="title" :maxlength="80" :disabled="busy" placeholder="训练名称"/>
          <FieldPicker :range="kindLabels" :value="kinds.indexOf(kind)" label="类型" :disabled="busy" @change="kind=kinds[Number($event.detail.value)]"><view class="input">{{kindLabels[kinds.indexOf(kind)]}}</view></FieldPicker>
          <input v-if="kind!=='rest'" class="input spaced" type="digit" v-model.number="km" :disabled="busy" placeholder="公里"/>
          <button class="secondary" :disabled="busy || !canAdd" @click="add">加入变更</button>
          <text v-for="(op,index) in pending" :key="index" class="body">{{op.date}} 第 {{op.session_index}} 堂 · {{op.title}} {{op.distance_km}} km</text>
          <button class="primary" :disabled="busy || !pending.length" @click="prepare">查看变更预览</button>
          <button v-if="pending.length" class="quiet-action" :disabled="busy" @click="pending=[]">清空待预览变更</button>
        </view>
        <view v-if="preview" class="card">
          <text class="item-title">请确认未来课表调整</text>
          <text v-if="replaces" class="notice-text">替换将覆盖原课程的结构和目标。</text>
          <view v-for="(entry,i) in preview.preview.entries" :key="i" class="spaced">
            <text class="body">{{entry.operation.date}} 第 {{entry.operation.session_index}} 堂 · {{entry.before ? entry.before.title+' → ' : '新增 '}}{{entry.operation.title}} {{entry.operation.distance_km}} km</text>
            <text v-if="entry.before" class="muted">原内容 {{entry.before.planned_content}} {{describe(entry.before.structured_workout)}}</text>
          </view>
          <PlanImpact :impact="preview.preview.impact" />
          <button class="primary" :disabled="busy || !preview.content_hash || !(preview.proposal_ref || preview.preview_ref)" @click="apply">确认应用以上变更</button>
          <button class="secondary" :disabled="busy" @click="discard">返回编辑</button>
        </view>
      </template>
    </view>
  </scroll-view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import {computed,ref} from 'vue'
import {onShow,onHide,onUnload} from '@dcloudio/uni-app'
import {api,auth,requireAuth} from '../../services/runtime'
import {useTheme, themeStyle} from '../../services/theme'
import {turnId} from '../../utils/id'
import {PageScope} from '../../services/page-scope'
import PlanImpact, { type Impact } from '../../components/training/PlanImpact.vue'
import StatePanel from '../../components/common/StatePanel.vue'
import FieldPicker from '../../components/common/FieldPicker.vue'
const themeClass=useTheme()
const scope=new PageScope(()=>auth.epoch())
const loading=ref(false), error=ref('')
const describe=(value:unknown)=>value?JSON.stringify(value):''

type Mode = 'DISABLED' | 'REQUIRE_APPROVAL' | 'DIRECT_WRITE';
type Settings = { reviews_available: boolean; plan_actions_available: boolean; review_enabled: boolean; plan_mode: Mode;
  grant_version: number; active_cycle_id: number | null; through_date: string | null; today: string; allow_create: boolean; allow_update: boolean; max_operations: number };

type Operation = { operation: 'CREATE' | 'UPDATE'; date: string; session_index: number; title: string; distance_km: number;
  training_type: string; workout_id?: number; expected_version?: number };
type Target = { workout_id: number; revision: number; session_index: number; title: string; modifiable: boolean };
type Written = Pick<Target, 'workout_id' | 'session_index' | 'title'> & { date: string };
type Receipt = { state: string; proposal_ref?: string; preview_ref?: string; content_hash?: string;
  preview: { entries: { operation: Operation; before: null | { title: string; planned_content: string; structured_workout?: unknown } }[]; impact?: Impact };
  result?: { verified: boolean; code?: string; workouts?: Written[] } };
const modeLabel: Record<Mode, string> = { DISABLED: '只读', REQUIRE_APPROVAL: '逐次确认', DIRECT_WRITE: '限域直写' };
const settings = ref<Settings>(); const busy = ref(false); const notice = ref(''); const confirmedPulse = ref(false);
const mode = ref<Mode>('DISABLED'); const review = ref(false); const through = ref(''); const consent = ref(false);
const createAllowed = ref(false); const updateAllowed = ref(false);
const day = ref(''); const title = ref(''); const kind = ref('easy'); const km = ref(8); const slot = ref(1);
const target = ref(''); const targets = ref<Target[]>([]); const pending = ref<Operation[]>([]);
const command = ref('');
const written = ref<Written[]>([]);
const preview = ref<Receipt>(); let requestId = ''; 
const replaces = computed(() => preview.value?.preview.entries.some(entry=>!!entry.before))
let targetSequence = 0;
const canAdd = computed(() => !!settings.value && !!day.value && !!title.value.trim()
  && pending.value.length < settings.value.max_operations && (kind.value === 'rest' || (typeof km.value === 'number' && km.value > 0))
  && (target.value ? settings.value.allow_update : settings.value.allow_create));
function hydrate(result: Settings) {
  settings.value = result;
  mode.value = result.plan_mode;
  if(result.plan_mode!=='REQUIRE_APPROVAL' && kind.value==='long_run') kind.value='easy';
  through.value = result.through_date || '';
  createAllowed.value = result.allow_create;
  updateAllowed.value = result.allow_update;
  review.value = result.review_enabled;
  consent.value = false;
}
async function saveGrant() {
  if (!settings.value || busy.value) return;
  const run = version; busy.value = true;
  try {
    const result = await request.put<Settings>('/coach/automation', {
      plan_mode: mode.value, cycle_id: settings.value.active_cycle_id, expected_grant_version: settings.value.grant_version,
      through_date: through.value || null, confirm_plan_scope: consent.value, allow_create: createAllowed.value,
      allow_update: updateAllowed.value, max_operations: mode.value === 'DIRECT_WRITE' ? 1 :
        settings.value.plan_mode === 'REQUIRE_APPROVAL' ? settings.value.max_operations : 7,
    });
    hydrate(result); pending.value = []; discard(); notice.value = '课表授权已保存。';
  } catch { if (!scope.current(run)) return; consent.value = false; notice.value = '未保存课表授权。请刷新页面，重新核对当前授权、日期范围和确认选项。'; }
  finally { if (scope.current(run)) busy.value = false; }
}
async function saveReview() {
  const run = version; busy.value = true;
  try {
    const result = await request.put<Settings>('/coach/automation/reviews', { enabled: !settings.value?.review_enabled });
    hydrate(result); 
    notice.value = result.review_enabled ? '以后同步的新训练将在这里显示。' : '跑后复盘已关闭。';
    
  } catch { if (!scope.current(run)) return; notice.value = '未保存跑后复盘设置。'; }
  finally { if (scope.current(run)) busy.value = false; }
}
async function readTargets() {
  const sequence = ++targetSequence;
  target.value = ''; targets.value = [];
  if (!day.value) return;
  try {
    const result = await request.get<Target[]>('/coach/plan-actions/calendar?day=' + encodeURIComponent(day.value));
    if (sequence === targetSequence && scope.current(version)) targets.value = result;
  } catch { if (sequence === targetSequence) notice.value = '无法读取这一天的课表。'; }
}
function add() {
  if (!canAdd.value || !kinds.value.includes(kind.value) || busy.value) return;
  const old = targets.value.find(item => String(item.workout_id) === target.value && item.modifiable);
  if (target.value && !old) return;
  pending.value.push({ date: day.value, operation: old ? 'UPDATE' : 'CREATE', title: title.value.trim(),
    session_index: old?.session_index ?? slot.value, training_type: kind.value, distance_km: kind.value === 'rest' ? 0 : km.value,
    ...(old ? { workout_id: old.workout_id, expected_version: old.revision } : {}) });
  title.value = '';
}
function discard() { preview.value = undefined; requestId = ''; }
async function parseCommand() {
  if (!settings.value || pending.value.length >= settings.value.max_operations || busy.value) return;
  const run = version; busy.value = true;
  try {
    const op = await request.post<Operation>('/coach/plan-actions/resolve-command', { text: command.value.trim() });
    pending.value.push(op); command.value = ''; notice.value = '';
  } catch { if (!scope.current(run)) return; notice.value = '没有解析到唯一且可修改的课程。请指定日期和堂次，或者使用表单。'; }
  finally { if (scope.current(run)) busy.value = false; }
}
async function prepare() {
  if (busy.value || !pending.value.length || preview.value) return;
  const run = version; busy.value = true;
  try {
    requestId = turnId();
    preview.value = await request.post<Receipt>('/coach/plan-actions', {
      execution: settings.value?.plan_mode === 'DIRECT_WRITE' ? 'PREVIEW' : 'PROPOSE',
      operations: pending.value, client_request_id: requestId,
    });
    notice.value = '';
  } catch { if (!scope.current(run)) return; notice.value = '无法预览。请核对日期、课表版本、堂次和授权范围。'; }
  finally { if (scope.current(run)) busy.value = false; }
}
async function apply() {
  if (!preview.value?.content_hash || busy.value || !(preview.value.proposal_ref || preview.value.preview_ref)) return;
  const item = preview.value;
  const run = version; busy.value = true;
  try {
    const result = item.proposal_ref
      ? await request.post<Receipt>('/coach/plan-actions/' + encodeURIComponent(item.proposal_ref) + '/confirm', { content_hash: item.content_hash })
      : await request.post<Receipt>('/coach/plan-actions', { execution: 'EXECUTE', operations: pending.value,
        client_request_id: requestId, preview_ref: item.preview_ref, content_hash: item.content_hash });
    const verified = result.state === 'APPLIED' && !!result.result?.verified;
    notice.value = verified ? '课表已写入并回读核对。' : '未完成改课：请返回重新核对授权和课表。';
    written.value = verified ? (result.result?.workouts ?? []) : [];
    if (verified) { confirmedPulse.value = false; setTimeout(() => { confirmedPulse.value = true }, 16); setTimeout(() => { confirmedPulse.value = false }, 1300); }
    pending.value = []; discard(); await readTargets();
  } catch { if (!scope.current(run)) return; notice.value = '未确认结果。可以在当前预览上再次核对，同一请求不会重复执行。'; }
  finally { if (scope.current(run)) busy.value = false; }
}

const modes:Mode[]=['DISABLED','REQUIRE_APPROVAL','DIRECT_WRITE']
const modeLabels=modes.map(value=>modeLabel[value])
const kinds=computed(()=>settings.value?.plan_mode==='REQUIRE_APPROVAL'?['easy','recovery','rest','long_run']:['easy','recovery','rest'])
const kindLabels=computed(()=>['轻松跑','恢复跑','休息','长距离'].slice(0,kinds.value.length))
const targetNames=computed(()=>['新增'].concat(targets.value.map(row=>(row.modifiable?'':'不可修改 · ')+'第 '+row.session_index+' 堂 '+row.title)))
const targetTitle=computed(()=>targetNames.value[targets.value.findIndex(row=>String(row.workout_id)===target.value)+1])
function chooseTarget(index:string){
 const row=targets.value[Number(index)-1]
 if(row && !row.modifiable){notice.value='该堂训练不可修改';return}
 target.value=row?String(row.workout_id):''
}
let version=0
async function guard<T>(operation:import('../../adapters/transport/types').RequestOperation<T>){
 const run=version
 const result=await scope.wait(operation)
 if(!scope.current(run)) throw Error('STALE')
 return result
}
const request={
 get:<T,>(path:string)=>guard(api.get<T>(path)),
 post:<T,>(path:string,payload:object)=>guard(api.post<T>(path,payload)),
 put:<T,>(path:string,payload:object)=>guard(api.put<T>(path,payload))
}
async function load(){
 const run=version=scope.begin()
 loading.value=true;error.value=''
 try{
  if(!await requireAuth()||!scope.current(run))return
  hydrate(await request.get<Settings>('/coach/automation'))
 }catch{if(scope.current(run))error.value='无法读取授权设置，请检查连接。'}
 finally{if(scope.current(run))loading.value=false}
}
function clear(){
 scope.stop();targetSequence++;discard();busy.value=false;notice.value='';settings.value=undefined
 pending.value=[];written.value=[];targets.value=[];target.value='';day.value='';command.value='';title.value='';consent.value=false
}
onShow(load);onHide(clear);onUnload(clear)
</script>
