<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/workspace/pace-profile" />
  <!-- #endif -->
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen" :scroll-into-view="keyboard.state.scrollTarget">
    <view class="page">
      <text class="subtitle">计算不是成绩承诺。自述比赛成绩不会变成设备已验证记录。</text>
      <StatePanel :loading="loading" :error="error" @retry="load" />

      <view class="grid-2-cal">
        <!-- Left Column: Calculator Form -->
        <view class="card">
          <text class="item-title">计算 VDOT 与配速区间</text>
          <RunnerForm class="runner-form-host" :fields="fields" :values="values" :disabled="busy" @update="updateValue" @fieldFocus="keyboard.onFocus" @fieldBlur="keyboard.onBlur" @keyboardChange="keyboard.onKeyboardHeightChange" />
          <text class="field-label">比赛用时 · {{ clock(resultSeconds, true) }}</text>
          <ClockWheel :seconds="resultSeconds" :hours="true" @update="changeTime" />
          <button class="primary calc-btn" :disabled="busy" @click="calculate">计算配速参考</button>
        </view>

        <!-- Right Column: Result Zones & Saved Profiles -->
        <view class="vdot-right">
          <view v-if="calculation != null" class="card hero">
            <text class="hero-label">计算结果</text>
            <view class="vdot-hero-row">
              <text class="num-lg vdot-num">{{ metric(calculation.vdot) }}</text>
              <text class="unit" style="font-size: 16px">VDOT</text>
            </view>
            <text v-if="calculation.age_reference" class="muted">{{ calculation.age_reference }}</text>
            <view class="zone-list">
              <view v-for="zone in calculation.zones" :key="zone.zone_code" class="data-row">
                <view class="zone-left">
                  <text class="z-pill" :style="{ backgroundColor: zoneColor(zone.zone_code) }">{{ zone.zone_code }}</text>
                  <text class="body">{{ zone.zone_name }}</text>
                </view>
                <text class="num zone-pace">{{ zone.target_pace_text }}</text>
              </view>
            </view>
            <button class="secondary full-btn" :disabled="busy" @click="saveConfirm = true">准备保存为档案</button>
          </view>

          <view v-if="saveConfirm" class="notice">
            <text class="body">确认以“{{ values.name }}”保存本次用户输入成绩与配速参考？不会自动应用配速规则。</text>
            <view class="cta-row">
              <button class="primary cta-half" :disabled="busy" @click="save">确认保存档案</button>
              <button class="secondary cta-half-last" :disabled="busy" @click="saveConfirm = false">取消</button>
            </view>
          </view>

          <view v-if="notice" class="inline-success-box"><text class="inline-success-text">{{ notice }}</text></view>

          <view class="card">
            <text class="item-title">我的配速档案</text>
            <text v-if="!loading && profiles.length === 0" class="muted spaced">暂无已保存档案，可在左侧计算后保存。</text>
            <view v-for="item in profiles" :key="item.id" :class="['profile-row', { chosen: selected?.id === item.id }]" @click="select(item.id)">
              <view>
                <text class="body" style="font-weight: 650">{{ item.name }} →</text>
                <text class="muted">VDOT {{ metric(item.vdot) }} · {{ clock(item.race_result_seconds, true) }}</text>
              </view>
              <text class="muted">查看 ›</text>
            </view>
          </view>

          <view v-if="selected != null" class="card">
            <text class="item-title">{{ selected.name }}</text>
            <view class="zone-list">
              <view v-for="zone in selected.zones" :key="zone.zone_code" class="data-row">
                <view class="zone-left">
                  <text class="z-pill" :style="{ backgroundColor: zoneColor(zone.zone_code) }">{{ zone.zone_code }}</text>
                  <text class="body">{{ zone.zone_name }}</text>
                </view>
                <text class="num zone-pace">{{ zone.target_pace_text }}</text>
              </view>
            </view>
            <button class="primary full-btn" :disabled="busy" @click="applyConfirm = true">准备应用到配速规则</button>
          </view>

          <view v-if="applyConfirm" class="notice">
            <text class="error-text">将以所选档案覆盖对应个人配速规则，不直接改写每日计划。请核对上述全部区间。</text>
            <view class="cta-row">
              <button class="primary cta-half" :disabled="busy" @click="apply">确认更新配速规则</button>
              <button class="secondary cta-half-last" :disabled="busy" @click="applyConfirm = false">取消</button>
            </view>
          </view>
        </view>
      </view>
      <view :style="{ height: keyboard.state.spacerHeight + 'px' }" />
    </view>
  </scroll-view>
</template>

<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import { useTheme, themeStyle } from '../../services/theme'
import { useKeyboardAvoidance } from '../../services/keyboard'
import { ref } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { api, auth, requireAuth } from '../../services/runtime'
import { PageScope } from '../../services/page-scope'
import { formPayload, positiveId } from '../../domain/runner-workspace'
import type { FormField } from '../../domain/runner-workspace'
import { clock } from '../../domain/pace'
import { metric } from '../../utils/display'
import StatePanel from '../../components/common/StatePanel.vue'
import RunnerForm from '../../components/common/RunnerForm.vue'
import ClockWheel from '../../components/common/ClockWheel.vue'

interface Zone { zone_code: string; zone_name: string; target_pace_text: string }
interface Profile { id: number; name: string; vdot: number; race_result_seconds: number; zones?: Zone[] }

function zoneColor(code: string): string {
  const map: Record<string, string> = { REC: '#38bdf8', E: '#10b981', M: '#3b82db', T1: '#f59e0b', T2: '#f97316', I: '#e11d48', R: '#8b5cf6' }
  return map[code.toUpperCase()] || '#64748b'
}

const fields: FormField[] = [
  { key: 'name', label: '档案名称', required: true },
  { key: 'race_distance', label: '比赛距离', kind: 'choice', options: ['1500m', '3000m', '5000m', '10000m', 'half_marathon', 'marathon'], labels: ['1500 米', '3000 米', '5 公里', '10 公里', '半马', '全马'], required: true },
  { key: 'age', label: '年龄（选填）', kind: 'number', integer: true, min: 5, max: 120 },
  { key: 'sex', label: '计算用性别（可不提供）', kind: 'choice', options: ['unknown', 'male', 'female'], labels: ['不提供', '男', '女'], required: true },
]
const values = ref<Record<string, string>>({ name: '', race_distance: 'half_marathon', sex: 'unknown' })
const resultSeconds = ref(5400)
const calculation = ref<{ vdot: number; zones: Zone[]; age_reference?: string } | null>(null)
const profiles = ref<Profile[]>([])
const selected = ref<Profile | null>(null)
const loading = ref(false), busy = ref(false), error = ref(''), notice = ref(''), saveConfirm = ref(false), applyConfirm = ref(false)
const scope = new PageScope(() => auth.epoch())
let frozen: Record<string, unknown> | null = null

function updateValue(key: string, value: string): void { values.value = { ...values.value, [key]: value }; calculation.value = null; frozen = null; saveConfirm.value = false }
function changeTime(value: number): void { resultSeconds.value = value; calculation.value = null; frozen = null; saveConfirm.value = false }
async function load(): Promise<void> {
  const version = scope.begin(); loading.value = true; profiles.value = []; error.value = ''
  try { if (!(await requireAuth()) || !scope.current(version)) return; const result = await scope.wait(api.get<Profile[]>('/pace-profiles')); if (scope.current(version)) profiles.value = result }
  catch (e) { if (scope.current(version)) error.value = e instanceof Error ? e.message : '读取失败' } finally { if (scope.current(version)) loading.value = false }
}
async function calculate(): Promise<void> {
  if (busy.value) return; const version = scope.begin(); busy.value = true; error.value = ''
  try {
    const payload = formPayload(fields, values.value); if (resultSeconds.value <= 0) throw new Error('比赛用时必须大于 0'); payload.race_result = resultSeconds.value
    if (!(await requireAuth()) || !scope.current(version)) return
    const { name, ...request } = payload; const result = await scope.wait(api.post<typeof calculation.value>('/pace-calculator/calculate', request))
    if (scope.current(version)) { calculation.value = result; frozen = payload }
  } catch (e) { if (scope.current(version)) error.value = e instanceof Error ? e.message : '计算失败' } finally { if (scope.current(version)) busy.value = false }
}
async function save(): Promise<void> {
  if (busy.value || !saveConfirm.value || frozen == null) return; const payload = frozen, version = scope.begin(); busy.value = true
  try { if (!(await requireAuth()) || !scope.current(version)) return; await scope.wait(api.post('/pace-profiles', payload)); if (scope.current(version)) { saveConfirm.value = false; notice.value = '配速档案已保存，规则尚未更新。'; await load() } }
  catch (e) { if (scope.current(version)) error.value = (e instanceof Error ? e.message : '保存失败') + '。超时后先读取档案列表，不重复保存。' } finally { if (scope.current(version)) busy.value = false }
}
async function select(id: number): Promise<void> {
  if (busy.value) return; const version = scope.begin(); busy.value = true; selected.value = null; applyConfirm.value = false
  try { if (!(await requireAuth()) || !scope.current(version)) return; const result = await scope.wait(api.get<Profile>('/pace-profiles/' + positiveId(id))); if (scope.current(version)) selected.value = result }
  catch (e) { if (scope.current(version)) error.value = e instanceof Error ? e.message : '读取失败' } finally { if (scope.current(version)) busy.value = false }
}
async function apply(): Promise<void> {
  if (busy.value || !applyConfirm.value || selected.value == null) return; const id = selected.value.id, version = scope.begin(); busy.value = true
  try { if (!(await requireAuth()) || !scope.current(version)) return; const result = await scope.wait(api.post<{ updated_count: number }>('/pace-profiles/' + positiveId(id) + '/apply-to-pace-rules', {})); if (scope.current(version)) { applyConfirm.value = false; notice.value = '已更新 ' + result.updated_count + ' 条个人配速规则。' } }
  catch (e) { if (scope.current(version)) error.value = e instanceof Error ? e.message : '更新失败' } finally { if (scope.current(version)) busy.value = false }
}
const keyboard = useKeyboardAvoidance()
function hide(): void { keyboard.reset(); scope.stop(); values.value = { name: '', race_distance: 'half_marathon', sex: 'unknown' }; resultSeconds.value = 5400; profiles.value = []; selected.value = null; calculation.value = null; frozen = null; saveConfirm.value = false; applyConfirm.value = false; busy.value = false }
onShow(() => { void load() }); onHide(hide); onUnload(hide)
const themeClass = useTheme()
</script>

<style scoped>
.vdot-right { display: flex; flex-direction: column; gap: 14px; }
.vdot-hero-row { display: flex; flex-direction: row; align-items: baseline; gap: 6px; margin: 4px 0 10px; }
.vdot-num { font-size: 52px; }
.zone-list { margin: 8px 0 10px; border-top: 1px solid var(--rule); }
.zone-left { display: flex; flex-direction: row; align-items: center; gap: 8px; }
.z-pill { font-size: 11px; font-weight: 750; padding: 2px 8px; border-radius: 6px; color: #fff; min-width: 34px; text-align: center; }
.zone-pace { font-size: 15px; color: var(--ink); }
.profile-row { display: flex; flex-direction: row; align-items: center; justify-content: space-between; padding: 12px 6px; border-bottom: 1px solid var(--rule); cursor: pointer; border-radius: 10px; }
.profile-row:last-child { border-bottom: 0; }
.profile-row.chosen { background-color: var(--soft); }
.calc-btn, .full-btn { width: 100%; max-width: none !important; }
</style>
