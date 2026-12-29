<template>
  <div class="page-stack">
    <PageHeader title="洛教练记忆" subtitle="只有你确认的偏好和安排才会用于训练讨论，不会修改正式课表。" />
    <section class="memory-panel" aria-live="polite">
      <p v-if="notice">{{ notice }}</p>
      <p v-if="!state">正在读取记忆设置…</p>
      <p v-else-if="!state.available">长期记忆功能暂未开放。</p>
      <template v-else>
        <div class="memory-toggle-card">
          <SettingRow
            title="启用跨会话记忆"
            description="启用后，相关已确认偏好可能随训练问题发送给配置的教练模型。关闭后停止新增和用于回答；可继续查看和删除已有记忆。"
            :disabled="busy"
            :loading="busy"
          >
            <label class="gl-toggle-wrap">
              <input type="checkbox" class="gl-toggle-input" aria-label="启用跨会话记忆" :checked="state.enabled" :disabled="busy" @change="toggle" />
              <span class="gl-toggle-track" aria-hidden="true" />
            </label>
          </SettingRow>
        </div>
        <h2>当前正式目标</h2>
        <p v-if="state.profile?.current_cycle">
          {{ state.profile.current_cycle.name }} · {{ state.profile.current_cycle.race_name || '未填写目标赛事' }}
          {{ state.profile.current_cycle.race_date || '' }}
          {{ state.profile.current_cycle.target_result ? ' · 目标 ' + state.profile.current_cycle.target_result : '' }}
          （来自正式训练周期）
        </p>
        <p v-else>没有有效的正式训练周期。</p>
        <router-link to="/training-plan">管理正式计划</router-link>
        <template v-if="insights">
          <h2>洛教练了解的我</h2>
          <p v-for="window in insights.training_windows" :key="window.days">
            最近 {{ window.days }} 天（{{ window.start }} 至 {{ window.end }}）：{{ window.distance_km ?? '未知' }}<span v-if="window.distance_km != null"> 公里</span>
            · {{ window.sessions }} 条完成记录 · 来源：训练日志
          </p>
          <p v-if="insights.configured_pace">配置 VDOT：{{ insights.configured_pace.vdot }}（配速档案，非当前能力测量）</p>
          <h2>已观察训练时间</h2>
          <p v-if="insights.profile_sections?.runner_behavior.run_times.sample_count">
            最近 28 天设备活动：早晨 {{ insights.profile_sections.runner_behavior.run_times.morning }} 次，晚上 {{ insights.profile_sections.runner_behavior.run_times.evening }} 次；此处为记录统计，偏好见下方。
          </p><p v-else>暂无可用设备活动时间。</p>
          <h2>教练观察</h2>
          <p v-if="insights.observation">同类已记录训练：{{ insights.observation.range_start }} 至 {{ insights.observation.range_end }}；
            {{ insights.observation.sample_count }} 个历史对照样本。未控制坡度、天气和恢复条件，不说明体能变化。</p>
          <p v-else>没有足够可比的记录。</p>
          <h2>教练经历</h2>
          <p v-for="entry in insights.experiences" :key="entry.source_ref">
            {{ entry.plan_applied ? '已应用的调整提案' : '未应用的调整提案' }} · {{ entry.updated_at.slice(0, 10) }} ·
            后续关联训练日志 {{ entry.linked_records.length }} 条（不等于证明建议执行或有效）
          </p>
          <p v-if="!insights.experiences.length">暂无调整提案。</p>
        </template>
        <section v-if="state.enabled">
          <h2>个人训练响应观察</h2>
          <p>Shadow Mode · 仅供观察与人工审阅，不能用于自动调整正式训练。</p>
          <button :disabled="busy" @click="loadResponses">读取最新观察</button>
          <template v-if="responses">
            <p>{{ responses.as_of }} · {{ responses.phase_name || '阶段未知' }}</p>
            <p v-if="!responses.hypotheses.length">没有可展示的有效样本。</p>
            <article v-for="item in responses.hypotheses" :key="item.hypothesis_type" class="response-observation">
              <strong>{{ item.statement }}</strong>
              <p>{{ responseStatus[item.status] || item.status }} · {{ item.sample_count }} 个样本 · {{ item.observation_window.start }} 至 {{ item.observation_window.end }}
                <span v-if="item.previous_status && item.previous_status !== item.status">· 上次 {{ responseStatus[item.previous_status] }}</span></p>
              <p v-if="describeResponseSummary(item)" class="response-stat">{{ describeResponseSummary(item) }}</p>
              <small>{{ item.limitations[item.limitations.length-1] }}</small>
              <details><summary>查看支持与反对证据</summary>
                <small>{{ item.limitations.join(' ') }}</small>
                <p v-for="(sample,index) in item.observations" :key="index">
                  {{ sample.date }} · {{ responseStatus[sample.direction] }} · {{ describeResponseObservation(sample) }}<br/>
                  <small>来源 {{ sample.evidence_refs.join('、') }}</small>
                </p>
              </details>
              <button :disabled="busy" @click="suppress(item.hypothesis_type)">这项观察不准确，停止使用</button>
            </article>
            <p v-if="responses.suppressed_types.length">已停止使用 {{ responses.suppressed_types.length }} 类观察；可在下方记忆管理中删除对应限制。</p>
            <h3>已确认调整的后续观察</h3>
            <p v-if="!responses.feedback_links.length">暂无已确认调整的后续观察。</p>
            <p v-for="link in responses.feedback_links" :key="link.version_ref+link.planned_workout_ref">
              {{ link.planned_date }} · {{ feedbackStatus[link.status] || link.status }} · 计划 {{ link.planned_distance_km ?? '未知' }} km · 实际 {{ link.actual_distance_km ?? '未记录' }} km · 次日疲劳 {{ link.fatigue_next_day ?? '未记录' }}
              <small>{{ link.proposal_ref }} · {{ link.version_ref }} · {{ link.actual_record_ref || '暂无关联日志' }}</small>
            </p>
            <p v-for="line in responses.limitations" :key="line">{{ line }}</p>
          </template>
        </section>
        <form v-if="state.enabled" @submit.prevent="preview">
          <label for="memory-command">拟保存的偏好</label>
          <input id="memory-command" v-model="command" placeholder="例如：记住我以后每周五休息" maxlength="200" required />
          <button :disabled="busy">预览</button>
        </form>
        <p v-if="draft">待保存：{{ description(draft) }}
          <button :disabled="busy" @click="propose">加入待确认</button>
        </p>
        <h2>待确认与有效记忆</h2>
        <p v-if="!state.items.length">暂无记忆。</p>
        <article v-for="item in state.items" :key="item.id">
          <strong>{{ description(item) }}</strong>
          <small>{{ item.status === 'active' ? '你已确认' : '待确认' }} · 版本 {{ item.version }} · {{ item.updated_at.slice(0,10) }}</small>
          <button v-if="item.source_ref" :disabled="busy" @click="showSource(item.id)">查看来源消息</button>
          <p v-if="sourceId===item.id">{{sourceText}}</p>
          <small>来源 {{item.source_type==='user_turn'?'你发送的对话':'你确认的结构化输入'}} <span v-if="item.source_ref">· {{item.source_ref}}</span></small>
          <small v-if="item.kind.startsWith('GOAL_')">候选不改变正式目标；正式调整请前往计划管理。</small>
          <div>
            <template v-if="item.status === 'pending_confirmation' && state.enabled">
              <button :disabled="busy" @click="decide(item.id, 'confirm')">采纳此记忆</button>
              <button :disabled="busy" @click="decide(item.id, 'reject')">忽略此建议</button>
            </template>
            <button :disabled="busy" @click="erase(item.id)">删除此项及历史版本</button>
          </div>
        </article>
        <button :disabled="busy" @click="erase()">清除全部长期记忆</button>
      </template>
    </section>
  </div>
</template>
<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessageBox } from 'element-plus'
import request from '@/api/request'
import { describeMemory as description } from '@/api/runnerMemory'
import { SettingRow } from '@/design-system'
import { feedbackStatus, responseStatus, describeResponseObservation, describeResponseSummary, type PersonalResponseReport } from '@gaitlogic/shared'

interface Candidate { kind: string; value: string; valid_until: string | null }
interface MemoryItem extends Candidate { id: number; version: number; status: string; updated_at: string; source_type?:string; source_ref?:string|null }
interface State { available: boolean; enabled: boolean; items: MemoryItem[]; profile: {
  current_cycle: { name: string; race_name: string | null; race_date: string | null; target_result: string | null } | null
} | null }
const root = '/runner-memory'
const state = ref<State | null>(null)
interface Insights {
  profile_sections?: {runner_behavior:{run_times:{sample_count:number;morning:number;evening:number}}}
  configured_pace: { vdot: number } | null
  training_windows: { days: number; start: string; end: string; distance_km: number | null; sessions: number }[]
  observation: { sample_count: number; range_start: string; range_end: string } | null
  experiences: { source_ref: string; plan_applied: boolean; updated_at: string; linked_records: unknown[] }[]
}
const insights = ref<Insights | null>(null)
const responses = ref<PersonalResponseReport | null>(null)
const draft = ref<Candidate | null>(null)
const command = ref('')
const notice = ref('')
const sourceId=ref<number|null>(null), sourceText=ref('')
const busy = ref(false)
async function refresh() {
  sourceId.value=null; sourceText.value="";
  state.value = await request.get<State>(root)
  insights.value = null; responses.value = null
  if (state.value.enabled) {
    try { insights.value = await request.get<Insights>(root + '/insights', { skipErrorMessage: true }) }
    catch { notice.value = '记忆可正常管理，训练画像暂不可用。' }
  }
}
async function action(run: () => Promise<void>) {
  if (busy.value) return
  busy.value = true; notice.value = ''
  try { await run() } catch { notice.value = '操作未完成，请刷新后再试。' }
  finally { busy.value = false }
}
function loadResponses() {
  void action(async ()=> { responses.value = await request.get<PersonalResponseReport>(root+'/responses') })
}
function suppress(kind:string) {
  void action(async ()=> { await request.post(root+'/responses/'+kind+'/suppress'); await refresh()
    responses.value = await request.get<PersonalResponseReport>(root+'/responses') })
}
function showSource(id:number) {
  void action(async()=> {
    const source=await request.get<{message?:string|null}>(root+'/'+id+'/source')
    sourceId.value=id; sourceText.value=source.message || '原始消息已不可用。'
  })
}
function toggle(event: Event) {
  const input = event.target as HTMLInputElement
  const enabled = input.checked
  input.checked = state.value?.enabled ?? false
  void action(async () => { await request.put(root + '/setting', { enabled }); draft.value = null; await refresh() })
}
function preview() {
  void action(async () => {
    draft.value = null
    draft.value = await request.post<Candidate | null>(root + '/extract', { message: command.value })
    if (!draft.value) notice.value = '未识别可保存的明确偏好。可尝试「记住我喜欢坡跑」或「记住我这周五休息」。'
  })
}
function propose() {
  void action(async () => { await request.post(root, draft.value); draft.value = null; command.value = ''; await refresh() })
}
function decide(id: number, decision: 'confirm' | 'reject') {
  void action(async () => { await request.post(`${root}/${id}/${decision}`); await refresh() })
}
async function erase(id?: number) {
  try {
    await ElMessageBox.confirm(
      id == null ? '清除全部长期记忆？不会删除正式计划或训练记录。' : '删除此项以及它的所有历史版本？',
      id == null ? '清除全部长期记忆' : '删除长期记忆',
      {
        type: 'warning',
        confirmButtonText: id == null ? '确认清除' : '确认删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }
  void action(async () => { await request.delete(id == null ? root : root + '/' + id); await refresh() })
}
onMounted(() => action(refresh))
</script>
<style scoped>
.memory-panel {
  padding: 20px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--sh);
  color: var(--ink);
}
.memory-toggle-card {
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--wash);
  overflow: hidden;
  margin-bottom: 16px;
}
.gl-toggle-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  cursor: pointer;
}
.gl-toggle-input {
  position: absolute;
  opacity: 0;
  width: 44px;
  height: 26px;
  margin: 0;
  cursor: pointer;
}
.gl-toggle-track {
  width: 44px;
  height: 26px;
  border-radius: 999px;
  background: var(--field-line);
  padding: 3px;
  display: block;
  transition: background-color var(--dur-fast) ease;
}
.gl-toggle-track::before {
  content: "";
  display: block;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.24);
  transition: transform 240ms var(--spring);
}
.gl-toggle-input:checked + .gl-toggle-track {
  background: var(--vivid);
}
.gl-toggle-input:checked + .gl-toggle-track::before {
  transform: translateX(18px);
}
.gl-toggle-input:focus-visible + .gl-toggle-track {
  outline: 2px solid var(--vivid);
  outline-offset: 2px;
}
h2 {
  margin: 18px 0 8px;
  font-size: 16px;
  font-weight: 700;
  color: var(--ink);
}
h3 {
  margin: 14px 0 8px;
  font-size: 14.5px;
  font-weight: 680;
  color: var(--ink);
}
form, article {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
  margin: 10px 0;
}
article {
  padding: 12px 0;
  border-bottom: 1px solid var(--rule);
}
button {
  min-height: 34px;
  padding: 0 13px;
  border-radius: var(--radius-xs);
  border: 1px solid var(--rule);
  background: var(--wash);
  color: var(--ink);
  font-size: 13px;
  font-weight: 560;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, border-color var(--dur-fast) ease;
}
button:hover:not(:disabled) {
  background: var(--soft);
  border-color: color-mix(in srgb, var(--vivid) 32%, var(--edge));
  color: var(--a);
}
button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
input:not([type="checkbox"]) {
  flex: 1 1 220px;
  min-height: 36px;
  padding: 0 12px;
  border-radius: var(--radius-xs);
  border: 1px solid var(--field-line);
  background: var(--paper);
  color: var(--ink);
}
.response-observation {
  display: grid;
  gap: 6px;
  align-items: start;
  padding: 12px 14px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--wash);
}
.response-observation p { margin: 0; }
.response-observation .response-stat { font-weight: 650; }
.response-observation button { justify-self: start; }
small { color: var(--dim); }
@media (max-width: 768px) {
  .memory-panel { padding: 14px; }
}
</style>
