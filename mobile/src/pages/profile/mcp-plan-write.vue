<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/profile/mcp-plan-write" />
  <!-- #endif -->
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen"><view class="page">
    <view class="page-heading"><view class="heading-mark" /><text class="title">AI 课表权限与提案</text></view>
    <StatePanel :loading="loading" :error="error" @retry="load" />
    <text v-if="notice.length > 0" class="notice-text">{{ notice }}</text>
    <view v-if="policy != null" class="card">
      <text class="item-title">写入权限 · {{ modeLabel(policy.mode) }}</text>
      <text class="muted">仅影响尚未执行的本地课表，不修改训练日志，也不下发手表。</text>
      <button class="secondary" :disabled="busy || policy.mode === 'DISABLED'" @click="chooseMode('DISABLED')">禁止 AI 写入</button>
      <button class="secondary" :disabled="busy || policy.mode === 'REQUIRE_APPROVAL'" @click="chooseMode('REQUIRE_APPROVAL')">每次写入需要确认</button>
      <button v-if="policy.direct_write_enabled" class="secondary" :disabled="busy || policy.mode === 'DIRECT_WRITE'" @click="chooseMode('DIRECT_WRITE')">允许已授权客户端直接写入</button>
      <view v-if="confirmDirect" class="notice spaced">
        <text class="body">独立获得写入授权的 AI 客户端将无需逐次确认即可修改未开始的课表，可随时关闭。</text>
        <button class="primary" :disabled="busy" @click="savePolicy('DIRECT_WRITE')">确认开启直接写入</button>
        <button class="secondary" :disabled="busy" @click="confirmDirect = false">取消</button>
      </view>
    </view>
    <text class="section-title">课表提案</text>
    <button class="secondary" :disabled="busy || loading" @click="load">刷新提案</button>
    <text v-if="!loading && error.length === 0 && proposals.length === 0" class="muted">暂无课表提案。</text>
    <view v-for="proposal in proposals" :key="proposal.proposal_ref" class="card">
      <text class="item-title">{{ label(proposal.state) }} · {{ webOnly(proposal) ? 'Web 提案' : entries(proposal).length + ' 堂课' }}</text>
      <text v-if="webOnly(proposal)" class="muted">当前版本仅显示此提案的状态，请到 GaitLogic 网页查看完整差异并处理。</text>
      <text v-if="proposal.preview.authorization_mode === 'DIRECT_WRITE'" class="muted">预授权直接写入</text>
      <view v-for="entry in entries(proposal)" :key="entry.operation.date + ':' + entry.operation.session_index" class="spaced">
        <text class="body">{{ entry.operation.date }} · 第 {{ entry.operation.session_index }} 堂</text>
        <text v-if="entry.before != null" class="muted">变更前：{{ entry.before.planned_content }}</text>
        <text class="body">{{ entry.operation.operation === 'CREATE' ? '新增' : '变更后' }}：{{ entry.after.planned_content }}</text>
        <text v-if="entry.after.planned_distance_km != null" class="muted">距离 {{ entry.after.planned_distance_km }} km</text>
        <text v-if="entry.after.target_pace_text != null" class="muted">配速 {{ entry.after.target_pace_text }}</text>
        <text v-if="entry.after.focus_note != null" class="muted">{{ entry.after.focus_note }}</text>
      </view>
      <PlanImpact v-if="!webOnly(proposal)" :impact="proposal.preview.impact" />
      <text v-if="proposal.result != null && proposal.result.verified" class="notice-text">{{ webOnly(proposal) ? '已处理并完成回读核验。' : '已写入课表并完成回读核验。' }}</text>
      <button v-if="!webOnly(proposal) && proposal.state === 'PENDING' && policy != null && policy.mode !== 'DISABLED'" class="primary" :disabled="busy || loading" @click="prepare(proposal, 'approve')">确认提案</button>
      <button v-if="!webOnly(proposal) && (proposal.state === 'PENDING' || proposal.state === 'APPROVED')" class="secondary" :disabled="busy || loading" @click="prepare(proposal, 'reject')">拒绝提案</button>
      <view v-if="selectedRef === proposal.proposal_ref" class="notice spaced">
        <text class="body">{{ action === 'approve' ? '确认后，MCP 客户端可以执行本批次；本操作不会直接写入。' : '拒绝后，MCP 客户端将无法执行本批次。' }}</text>
        <button class="primary" :disabled="busy || loading" @click="submitProposal(proposal)">继续</button>
        <button class="secondary" :disabled="busy || loading" @click="selectedRef = ''">取消</button>
      </view>
    </view>
  </view></scroll-view>
</template>

<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import { ref } from 'vue'
import { onHide, onShow, onUnload } from '@dcloudio/uni-app'
import PlanImpact, { type Impact } from '../../components/training/PlanImpact.vue'
import StatePanel from '../../components/common/StatePanel.vue'
import { api, auth, requireAuth } from '../../services/runtime'
import { PageScope } from '../../services/page-scope'
import { useTheme, themeStyle } from '../../services/theme'

type Mode = 'DISABLED' | 'REQUIRE_APPROVAL' | 'DIRECT_WRITE'
type Action = 'approve' | 'reject'
interface Policy { mode: Mode; direct_write_enabled: boolean }
interface Operation { date: string; session_index: number; operation: string }
interface Before { planned_content: string }
interface After { planned_content: string; planned_distance_km: string | null; target_pace_text: string | null; focus_note?: string | null }
interface Entry { operation: Operation; before: Before | null; after: After }
interface Payload { impact?: Impact; version?: number; library_preview?: object | null; authorization_mode?: string; entries?: Entry[]; operation?: Operation; before?: Before | null; after?: After }
interface Proposal { proposal_ref: string; content_hash: string; state: string; preview: Payload; result: { verified: boolean } | null }
const themeClass = useTheme()
const path = '/training-plan-write'
const scope = new PageScope(() => auth.epoch())
const policy = ref<Policy | null>(null), proposals = ref<Proposal[]>([])
const loading = ref(false), busy = ref(false), confirmDirect = ref(false)
const error = ref(''), notice = ref(''), selectedRef = ref(''), action = ref<Action>('approve')
let visible = false
function modeLabel(mode: Mode): string {
  if (mode === 'DISABLED') return '禁止写入'
  if (mode === 'DIRECT_WRITE') return '允许直接写入'
  return '需确认'
}
function label(state: string): string {
  if (state === 'PENDING') return '待确认'
  if (state === 'APPROVED') return '已确认，待执行'
  if (state === 'APPLIED') return '已写入'
  if (state === 'EXPIRED') return '已过期'
  if (state === 'REJECTED') return '已拒绝'
  if (state === 'CONFLICT') return '发生冲突，未写入'
  return '状态待核实'
}
function webOnly(item: Proposal): boolean {
  const data = item.preview
  return data.library_preview != null || (data.version != null && data.version !== 1 && data.version !== 2)
}
function entries(item: Proposal): Entry[] {
  if (webOnly(item)) return []
  const data = item.preview
  if (data.entries != null) return data.entries
  if (data.operation == null || data.after == null) return []
  return [{ operation: data.operation, before: data.before == null ? null : data.before, after: data.after }]
}
async function load(): Promise<void> {
  if (busy.value || !visible) return
  await requireAuth().then(async (allowed) => {
    if (!allowed || !visible || busy.value) return
    const ver = scope.begin()
    loading.value = true; error.value = ''; selectedRef.value = ''; confirmDirect.value = false
    try {
      const pref = await scope.wait(api.get<Policy>(path + '/policy'))
      if (!scope.current(ver)) return
      policy.value = pref
      const items = await scope.wait(api.get<Proposal[]>(path + '/proposals'))
      if (scope.current(ver)) proposals.value = items
    } catch { if (scope.current(ver)) { policy.value = null; proposals.value = []; error.value = '暂时无法读取课表权限或提案，请刷新。' } }
    finally { if (scope.current(ver)) loading.value = false }
  })
}
function chooseMode(mode: Mode): void {
  if (busy.value || loading.value || policy.value == null || mode === policy.value.mode) return
  confirmDirect.value = mode === 'DIRECT_WRITE'
  if (!confirmDirect.value) void savePolicy(mode)
}
async function savePolicy(mode: Mode): Promise<void> {
  if (busy.value || loading.value || policy.value == null || (mode === 'DIRECT_WRITE' && (!confirmDirect.value || !policy.value.direct_write_enabled))) return
  const ver = scope.begin(); busy.value = true; error.value = ''; notice.value = ''
  try {
    const value = await scope.wait(api.put<Policy>(path + '/policy', { mode, confirm_direct_write: mode === 'DIRECT_WRITE' }))
    if (scope.current(ver)) { policy.value = value; notice.value = '写入权限已保存。' }
  } catch { if (scope.current(ver)) error.value = '未收到权限更新结果，请刷新核对后再试。' }
  finally { if (scope.current(ver)) { busy.value = false; confirmDirect.value = false } }
}
function prepare(item: Proposal, requested: Action): void {
  if (busy.value || loading.value || webOnly(item)) return
  selectedRef.value = item.proposal_ref; action.value = requested
}
async function submitProposal(item: Proposal): Promise<void> {
  if (busy.value || loading.value || webOnly(item) || selectedRef.value !== item.proposal_ref) return
  const requested = action.value
  if (requested === 'approve' && (item.state !== 'PENDING' || policy.value == null || policy.value.mode === 'DISABLED')) return
  if (requested === 'reject' && item.state !== 'PENDING' && item.state !== 'APPROVED') return
  const ver = scope.begin(); busy.value = true; error.value = ''; notice.value = ''
  try {
    const updated = await scope.wait(api.post<Proposal>(path + '/proposals/' + encodeURIComponent(item.proposal_ref) + '/' + requested, { content_hash: item.content_hash }))
    if (scope.current(ver)) proposals.value = proposals.value.map(value => value.proposal_ref === updated.proposal_ref ? updated : value)
  } catch { if (scope.current(ver)) error.value = '提案可能已过期或发生冲突，请刷新确认当前状态。' }
  finally { if (scope.current(ver)) { busy.value = false; selectedRef.value = '' } }
}
function reset(): void {
  visible = false
  scope.stop(); proposals.value = []; policy.value = null; selectedRef.value = ''; confirmDirect.value = false
  loading.value = false; busy.value = false; error.value = ''; notice.value = ''
}
onShow(() => { visible = true; void load() }); onHide(reset); onUnload(reset)
</script>

