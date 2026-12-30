<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/coach/index" />
  <!-- #endif -->
  <view
    :class="[themeClass, { 'has-context': contextVisible, 'kb-open': keyboard.state.height > 0 }]"
    :style="themeStyle"
    class="chat-shell"
  >
    <!-- #ifdef MP-WEIXIN -->
    <AmbientBackdrop />
    <!-- #endif -->

    <!-- Header (mobile topbar + desktop pane header) -->
    <view class="coach-page-head">
      <PageHeader title="Gilo 洛教练">
        <view class="chat-head">
          <view class="coach-identity">
            <view class="coach-badge-icon">
              <AppIcon name="gilo" :size="18" :color="accentInk" />
            </view>
            <text class="chat-name">Gilo 洛教练</text>
          </view>
          <view class="chat-head-actions">
            <!-- #ifdef H5 -->
            <button class="head-pill ctx-toggle" @click="contextOpen = !contextOpen">
              {{ contextVisible ? '收起上下文' : '上下文' }}
            </button>
            <!-- #endif -->
            <button class="head-pill" @click="platform.navigate('/pages/workspace/automation')">复盘授权</button>
          </view>
        </view>
      </PageHeader>
    </view>

    <!-- #ifdef H5 -->
    <CoachFacts v-if="contextVisible && ownerReady" />
    <!-- #endif -->

    <!-- Main Chat Feed -->
    <scroll-view
      scroll-y
      class="chat-feed"
      :scroll-into-view="scrollTarget"
      @scroll="onFeedScroll"
      @touchstart="navSwipe.start"
      @touchmove="navSwipe.move"
      @touchend="navSwipe.end"
      @touchcancel="navSwipe.cancel"
    >
      <view class="feed-pad">
        <StatePanel :loading="loading && history.length === 0" :error="error && !pendingTurn ? error : ''" @retry="load" />

        <!-- Welcome Empty State -->
        <view v-if="!loading && !error && history.length === 0" class="coach-welcome">
          <view class="welcome-emblem">
            <AppIcon name="gilo" :size="30" :color="accentInk" />
          </view>
          <text class="welcome-title">今天想聊什么？</text>
          <text class="welcome-sub">选一个常见问题，或直接输入你关心的数据与计划。</text>
          <view v-if="selected && !isTurnLocked" class="starter-grid">
            <button v-for="question in starters" :key="question.label" class="starter" @click="draft = question.text">
              <text class="starter-label">{{ question.label }}</text>
              <AppIcon name="right" :size="14" :color="dimInk" />
            </button>
          </view>
        </view>

        <!-- Post-run Review Cards -->
        <view v-for="card in postRuns" :key="card.record_ref" class="post-run-card">
          <view class="post-run-head">
            <text class="post-run-tag">跑后小结 · {{ card.date }}</text>
            <text class="num post-run-km">{{ card.distance_km }} km</text>
          </view>
          <text class="muted">{{ card.assessment }}</text>
          <button v-if="selected" :disabled="isTurnLocked" class="secondary post-run-btn" @click="draft = '帮我分析这次实际训练 ' + card.record_ref">深入复盘</button>
        </view>

        <button v-if="history.length < total" :disabled="loading || sending" class="more-messages" @click="more">查看更早的消息</button>

        <!-- Message List -->
        <view
          v-for="message in history"
          :key="message.id"
          :id="'msg-' + message.id"
          :class="message.role === 'user' ? 'user-message' : message.role === 'system' ? 'system-message' : 'coach-message'"
        >
          <view v-if="message.role !== 'user'" class="coach-meta">
            <AppIcon v-if="message.role === 'assistant'" name="gilo" :size="14" :color="accentInk" />
            <text class="coach-meta-name">{{ message.role === 'assistant' ? 'Gilo 洛教练' : '系统提示' }}</text>
            <text v-if="message.status !== 'completed' || message.lifecycle === 'cancelled'" :class="['meta-status', statusTone(message)]">
              {{ messageStatusLabel(message) }}
            </text>
          </view>
          <text v-else-if="message.status !== 'completed'" class="user-status">{{ messageStatusLabel(message) }}</text>

          <MarkdownMessage
            v-if="(message.content ?? '').trim().length > 0"
            class="coach-md-host"
            :content="message.content ?? ''"
            :annotations="visibleTerms(message.presentation)"
          />
          <view v-else-if="message.status === 'pending'" class="inline-progress">
            <view class="wave-bars">
              <view class="wave-bar" /><view class="wave-bar" /><view class="wave-bar" /><view class="wave-bar" />
            </view>
            <text class="inline-progress-text">{{ stageLabel(message.progress?.stage || 'QUEUED') }}</text>
          </view>
          <text v-else class="muted">{{ emptyMessageLabel(message) }}</text>

          <CoachStructuredResponse
            v-if="message.role === 'assistant' && message.status === 'completed'"
            :presentation="message.presentation"
            :evidence-refs="message.evidence_refs"
            :disabled="isTurnLocked"
            @question="sendSuggested(message.id, $event)"
            @proposal="platform.navigate('/pages/workspace/weekly?proposal_id=' + $event)"
          />
          <button v-if="message.role === 'assistant' && message.status === 'completed' && message.plan_job_id" class="quiet-action" @click="platform.navigate('/pages/workspace/ai-plan?job_id=' + message.plan_job_id)">查看训练计划草稿与进度</button>

          <text v-for="(warning, index) in message.warnings" :key="'w' + index" class="coach-warning">{{ warning.message }}</text>

          <view class="msg-actions">
            <button v-if="message.role === 'assistant' && message.content != null && message.content.trim().length > 0" class="copy-action" @click="platform.copy(message.content)">复制</button>
            <button v-if="message.role !== 'system' && !message.id.startsWith('local-')" class="copy-action" :disabled="isTurnLocked || loading" @click="erase(message.id)">删除消息</button>
          </view>
        </view>

        <!-- Streaming Live Preview & Progress Card -->
        <view v-if="sending && preview" class="coach-message streaming-preview">
          <view class="coach-meta">
            <AppIcon name="gilo" :size="14" :color="accentInk" />
            <text class="coach-meta-name">Gilo 洛教练</text>
          </view>
          <MarkdownMessage :content="preview" />
        </view>

        <view v-if="sending && progress != null && !progress.terminal" class="progress-card">
          <view class="wave-bars">
            <view class="wave-bar" /><view class="wave-bar" /><view class="wave-bar" /><view class="wave-bar" />
          </view>
          <view class="progress-copy">
            <text class="progress-title">{{ stageLabel(progress.stage) }}</text>
            <text class="muted">{{ progress.summary.length === 0 ? '请稍候' : progress.summary[progress.summary.length - 1].message }}</text>
          </view>
        </view>

        <!-- Pending / Reconciliation Banner -->
        <view v-if="turnPhase === 'pending_check' && pendingTurn.length > 0 && !sending" class="notice status-banner">
          <text class="notice-text">{{ error || '本轮回答尚待核对，请勿重复发送。页面切换或网络断开不代表服务端已停止。' }}</text>
          <view class="status-banner-actions">
            <button :disabled="checkingTurn" class="secondary check-turn-btn" @click="checkPending">
              {{ checkingTurn ? '正在核对…' : '核对本轮状态与消息' }}
            </button>
            <button :disabled="cancelling" class="quiet-action cancel-inline-btn" @click="cancelTurn">
              {{ cancelling ? '正在取消…' : '取消生成' }}
            </button>
          </view>
        </view>

        <!-- Failed Turn Banner with Manual Retry -->
        <view v-else-if="turnPhase === 'failed' && error && !sending" class="inline-error-box status-banner">
          <text class="error-text">{{ error }}</text>
          <view v-if="lastFailedText" class="status-banner-actions">
            <button :disabled="isTurnLocked || loading" class="secondary check-turn-btn" @click="retryFailed">重试发送</button>
          </view>
        </view>

        <view id="conversation-latest" class="latest-anchor" />
      </view>
    </scroll-view>

    <!-- Dedicated Composer Dock (solid background to prevent native input overlay/click interception) -->
    <view class="composer-dock" :style="composerDockStyle">
      <button v-if="userScrolledUp" class="scroll-bottom-pill" @click="returnToLatest">
        {{ sending ? '↓ 有新回复 · 回到底部' : '↓ 回到底部' }}
      </button>
      <view v-if="selected.length > 0" class="composer">
        <view class="send-row composer-pill">
          <view class="chat-input-wrap" @click="focusInput">
            <textarea
              v-model="draft"
              class="chat-input"
              auto-height
              :focus="inputFocused"
              :adjust-position="false"
              :disable-default-padding="true"
              :cursor-spacing="20"
              placeholder="询问训练记录、配速、计划或恢复…"
              :placeholder-style="placeholderStyle"
              :maxlength="4000"
              :disabled="isTurnLocked"
              @focus="onComposerFocus"
              @blur="onComposerBlur"
              @keyboardheightchange="onComposerKeyboard"
            />
          </view>
          <button
            v-if="pendingTurn.length > 0"
            class="stop-button"
            :disabled="cancelling"
            aria-label="取消生成"
            @click="cancelTurn"
          >
            <view class="stop-square" />
          </button>
          <button
            :class="['send-button', { 'send-button-disabled': loading || isTurnLocked || draft.trim().length === 0 }]"
            :disabled="loading || isTurnLocked || draft.trim().length === 0"
            aria-label="发送消息"
            @click="send"
          >
            <AppIcon name="up" :size="18" :color="sendIconColor" />
          </button>
        </view>
        <view v-if="sending && pendingTurn" class="pending-actions">
          <button class="quiet-action" @click="cancelWait">停止本页等待</button>
        </view>
      </view>
    </view>

    <!-- #ifdef MP-WEIXIN -->
    <FloatingTabBar active="/pages/coach/index" :hidden="keyboard.state.height > 0" hide-bottom-blur />
    <!-- #endif -->
  </view>
</template>

<script setup lang="ts">
// #ifdef H5
import CoachFacts from '../../components/training/CoachFacts.vue'
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
// #ifdef MP-WEIXIN
import AmbientBackdrop from '../../components/common/AmbientBackdrop.vue'
import FloatingTabBar from '../../components/common/FloatingTabBar.vue'
// #endif
import PageHeader from '../../components/common/PageHeader.vue'
import AppIcon from '../../components/common/AppIcon.vue'
import { useTheme, themeStyle, themeTokens } from '../../services/theme'
import { useKeyboardAvoidance, type KeyboardEventLike } from '../../services/keyboard'
import { ref, nextTick, computed } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { takeIntent } from '../../services/destinations'
import { api, auth, requireAuth, platform } from '../../services/runtime'
import { tabSwipe } from '../../utils/swipe'
import { ChatService } from '../../services/chat/service'
import { ApiError } from '../../services/api/client'
import type { Message, Progress } from '../../types/contracts'
import { turnId } from '../../utils/id'
import { emptyMessageText, messageStatus } from '../../utils/display'
import CoachStructuredResponse from '../../components/coach/CoachStructuredResponse.vue'
import { visibleTerms, type SuggestedQuestion, type FollowUpRef } from '../../utils/coachPresentation'
import MarkdownMessage from '../../components/coach/MarkdownMessage.vue'
import StatePanel from '../../components/common/StatePanel.vue'
import { streamTurn } from '../../services/chat/stream'
import { openStream, supportsStreaming } from '../../adapters/transport/stream'
import { getApiBaseUrl } from '../../config/environment'

type TurnPhase = 'idle' | 'processing' | 'pending_check' | 'completed' | 'failed' | 'cancelled'
const PENDING_STORAGE_KEY = 'gaitlogic.coach.pending_turn.v1'

const accentInk = computed(() => themeTokens.value['--a'])
const dimInk = computed(() => themeTokens.value['--dim'])
const sendIconColor = computed(() =>
  loading.value || isTurnLocked.value || draft.value.trim().length === 0
    ? themeTokens.value['--dim']
    : themeTokens.value['--on'],
)

function stageLabel(stage: string): string {
  const labels: Record<string, string> = {
    QUEUED: '正在排队准备',
    CONTEXT_LOADING: '正在读取对话',
    FACTS_LOADING: '正在读取训练记录',
    FACTS_READY: '训练记录已返回',
    GENERATING: '正在组织回答',
    VALIDATING: '正在核对回答',
    COMPLETED: '回答已完成',
    FAILED: '本次未完成',
  }
  return labels[stage] || '正在处理中'
}

function messageStatusLabel(message: Message): string {
  if (message.lifecycle === 'cancelled') return '已取消'
  if (message.status === 'pending') return stageLabel(message.progress?.stage || 'QUEUED')
  if (message.status === 'failed') return '未完成'
  return messageStatus(message.status)
}

function statusTone(message: Message): string {
  if (message.lifecycle === 'cancelled') return 'tone-muted'
  if (message.status === 'failed') return 'tone-err'
  if (message.status === 'pending') return 'tone-accent'
  return ''
}

function emptyMessageLabel(message: Message): string {
  if (message.lifecycle === 'cancelled') return '本轮已取消，未保存模型回答。'
  return emptyMessageText(message.status)
}

const starters = [
  { label: '我今天跑什么', text: '我今天跑什么？' },
  { label: '解读今日训练', text: '今天这次跑得怎么样？' },
  { label: '查看近期变化', text: '帮我分析近期训练量和关键课' },
  { label: '了解运动科学', text: '轻松跑和恢复跑有什么区别？' },
]

const preview = ref('')
const cancelling = ref(false)
const checkingTurn = ref(false)
const turnPhase = ref<TurnPhase>('idle')
const lastFailedText = ref('')
const service = new ChatService(api)
const scrollTarget = ref('')
const userScrolledUp = ref(false)
const inputFocused = ref(false)
const placeholderStyle = computed(() => `color: ${dimInk.value}; line-height: 22px;`)
let lastStreamScrollAt = 0
let feedClientHeight = 0
const keyboard = useKeyboardAvoidance()

function focusInput(): void {
  if (isTurnLocked.value) return
  inputFocused.value = true
}
function onComposerBlur(): void {
  inputFocused.value = false
  keyboard.onBlur()
}

const composerDockStyle = computed(() =>
  keyboard.state.height > 0 ? { paddingBottom: keyboard.state.height + 6 + 'px' } : {},
)
const isTurnLocked = computed(
  () => sending.value || (turnPhase.value === 'pending_check' && pendingTurn.value.length > 0),
)

function onFeedScroll(event: { detail?: { scrollTop?: number; scrollHeight?: number; deltaY?: number } }): void {
  const detail = event?.detail
  if (!detail || typeof detail.scrollTop !== 'number' || typeof detail.scrollHeight !== 'number') return
  if (feedClientHeight <= 0 && typeof uni !== 'undefined' && typeof uni.createSelectorQuery === 'function') {
    try {
      uni.createSelectorQuery()
        .select('.chat-feed')
        .boundingClientRect((rect: unknown) => {
          const h = (rect as { height?: number } | null)?.height
          if (typeof h === 'number' && h > 0) feedClientHeight = h
        })
        .exec()
    } catch { /* ignore unsupported selector query */ }
  }
  const viewH = feedClientHeight > 0 ? feedClientHeight : 560
  userScrolledUp.value = detail.scrollHeight - detail.scrollTop - viewH > 96
}

async function scrollLatest(force = false): Promise<void> {
  if (!force && userScrolledUp.value) return
  scrollTarget.value = ''
  await nextTick()
  scrollTarget.value = 'conversation-latest'
}
function returnToLatest(): void {
  userScrolledUp.value = false
  void scrollLatest(true)
}
function onComposerFocus(event?: KeyboardEventLike): void {
  inputFocused.value = true
  keyboard.onFocus('conversation-latest', event)
  void scrollLatest()
}
function onComposerKeyboard(event?: KeyboardEventLike): void {
  keyboard.onKeyboardHeightChange(event)
  if (keyboard.state.height > 0) void scrollLatest()
}

// #ifdef MP-WEIXIN
const onGlobalKeyboardHeight = (res: { height: number }) => {
  keyboard.onKeyboardHeightChange({ detail: { height: res?.height ?? 0 } })
  if ((res?.height ?? 0) > 0) void scrollLatest()
}
// #endif

const history = ref<Message[]>([])
const selected = ref('')
const draft = ref('')
type PostRunCard = { record_ref: string; date: string; distance_km: number; assessment: string }
const postRuns = ref<PostRunCard[]>([])
let cancelPostRuns: (() => void) | null = null

async function loadPostRuns(current: number): Promise<void> {
  const operation = api.get<PostRunCard[]>('/coach/post-run')
  cancelPostRuns = () => operation.cancel()
  try {
    const cards = await operation.promise
    if (current === generation) postRuns.value = cards
  } catch {
    /* Optional, does not affect chat. */
  } finally {
    if (current === generation) cancelPostRuns = null
  }
}

const loading = ref(false)
const sending = ref(false)
const error = ref('')
const total = ref(0)
const progress = ref<Progress | null>(null)
const pendingTurn = ref('')
let pendingConversation = ''
let owner: number | null = null
let page = 1
let generation = 0
let sendCancel: (() => void) | null = null
let cancelCancel: (() => void) | null = null
let pollTimer: ReturnType<typeof setTimeout> | null = null
let pollAttempts = 0

function savePendingStorage(conversationId: string, turn: string): void {
  if (!owner || !conversationId || !turn) return
  try {
    uni.setStorageSync(PENDING_STORAGE_KEY, { userId: owner, conversationId, turnId: turn })
  } catch {
    /* ignore storage error */
  }
}
function readPendingStorage(): { userId: number; conversationId: string; turnId: string } | null {
  try {
    const raw = uni.getStorageSync(PENDING_STORAGE_KEY) as { userId?: number; conversationId?: string; turnId?: string } | null
    if (raw && typeof raw.userId === 'number' && typeof raw.conversationId === 'string' && typeof raw.turnId === 'string') {
      return { userId: raw.userId, conversationId: raw.conversationId, turnId: raw.turnId }
    }
  } catch {
    /* ignore */
  }
  return null
}
function clearPendingStorage(): void {
  try { uni.removeStorageSync(PENDING_STORAGE_KEY) } catch { /* ignore */ }
}

function clearPollTimer(): void {
  if (pollTimer !== null) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
}

function describe(cause: unknown): string {
  return cause instanceof ApiError ? cause.message : '对话读取失败，请检查网络或登录状态后重试。'
}

function stop(): void {
  generation++
  clearPollTimer()
  preview.value = ''
  cancelling.value = false
  checkingTurn.value = false
  sendCancel?.(); sendCancel = null
  cancelCancel?.(); cancelCancel = null
  cancelPostRuns?.(); cancelPostRuns = null
  service.cancelReads()
  loading.value = false
  sending.value = false
}

function hide(): void {
  keyboard.reset()
  clearPollTimer()
  stop()
  progress.value = null
}

function resetOwner(): void {
  selected.value = ''
  pendingTurn.value = ''
  pendingConversation = ''
  turnPhase.value = 'idle'
  lastFailedText.value = ''
  clearPendingStorage()
  draft.value = ''
  history.value = []
  postRuns.value = []
  total.value = 0
  progress.value = null
  error.value = ''
}

function clearPendingState(nextPhase: TurnPhase = 'idle'): void {
  clearPollTimer()
  pollAttempts = 0
  pendingTurn.value = ''
  pendingConversation = ''
  turnPhase.value = nextPhase
  progress.value = null
  clearPendingStorage()
}

function setPendingState(conversationId: string, turn: string, phase: TurnPhase): void {
  pendingConversation = conversationId
  pendingTurn.value = turn
  turnPhase.value = phase
  savePendingStorage(conversationId, turn)
}

async function readMessages(id: string, current: number, requestedPage = 1): Promise<void> {
  const result = await service.messages(id, requestedPage)
  if (current !== generation) return
  const merged = requestedPage === 1
    ? result.items
    : history.value.concat(result.items.filter((item) => !history.value.some((stored) => stored.id === item.id)))
  history.value = merged.sort((a, b) => a.sequence_no - b.sequence_no)
  total.value = result.total
  page = requestedPage
  if (requestedPage === 1) await scrollLatest()
}

function conversationPath(): string {
  return '/coach/conversations/' + encodeURIComponent(selected.value)
}

async function erase(id: string): Promise<void> {
  if (isTurnLocked.value || loading.value) return
  const current = generation
  const conversation = selected.value
  const answer = await uni.showModal({
    title: '删除这条消息？',
    content: '将同时移除本轮问答和相关历史引用，删除后无法恢复。',
    confirmText: '删除',
    confirmColor: '#dc2626',
  })
  if (!answer.confirm || current !== generation || selected.value !== conversation || isTurnLocked.value || loading.value) return
  loading.value = true
  try {
    await api.delete(conversationPath() + '/messages/' + encodeURIComponent(id)).promise
    if (current === generation) await load()
  } catch (cause) {
    if (current === generation) error.value = describe(cause)
  } finally {
    if (current === generation) loading.value = false
  }
}

function scheduleReconcilePoll(delayMs?: number): void {
  clearPollTimer()
  if (!pendingTurn.value || !pendingConversation || pollAttempts >= 60) return
  const wait = delayMs ?? Math.min(1500 + pollAttempts * 150, 3000)
  pollTimer = setTimeout(() => {
    pollTimer = null
    if (pendingTurn.value && !sending.value && !checkingTurn.value) {
      void reconcilePendingTurn(true)
    }
  }, wait)
}

async function reconcilePendingTurn(silent = false): Promise<void> {
  const convId = pendingConversation
  const turn = pendingTurn.value
  if (!convId || !turn || checkingTurn.value || sending.value) return
  const current = generation
  checkingTurn.value = true
  pollAttempts += 1
  try {
    const result = await service.turnStatus(convId, turn)
    if (current !== generation || pendingTurn.value !== turn) return
    const statusLower = (result.message_status || '').toLowerCase()
    const lifeLower = (result.lifecycle || '').toLowerCase()
    const isTerminal =
      result.progress.terminal ||
      ['completed', 'failed', 'cancelled'].includes(statusLower) ||
      ['completed', 'failed', 'cancelled'].includes(lifeLower)
    if (!isTerminal) {
      progress.value = result.progress
      turnPhase.value = 'pending_check'
      if (!silent) error.value = '服务端仍在处理中（' + stageLabel(result.progress.stage) + '），请稍候再核对。'
      scheduleReconcilePoll()
      return
    }
    await readMessages(convId, current)
    if (current !== generation) return
    if (lifeLower === 'cancelled') {
      clearPendingState('cancelled')
      error.value = ''
    } else if (statusLower === 'completed') {
      clearPendingState('completed')
      draft.value = ''
      lastFailedText.value = ''
      error.value = ''
    } else {
      clearPendingState('failed')
      error.value = '本轮回复未能完成，可点击重试或重新发送。'
    }
  } catch (cause: unknown) {
    if (current !== generation || pendingTurn.value !== turn) return
    if (cause instanceof ApiError && cause.status === 404) {
      // Server may never have persisted the reservation. Check active_turn_id before unlocking.
      try {
        const timeline = await service.timeline(convId)
        if (current !== generation) return
        if (timeline.active_turn_id) {
          setPendingState(convId, timeline.active_turn_id, 'pending_check')
          await readMessages(convId, current)
          scheduleReconcilePoll(1500)
          return
        }
        clearPendingState('failed')
        await readMessages(convId, current)
        error.value = '服务端未收到该轮请求，可安全重试。'
        return
      } catch {
        // Keep pendingTurn for safety if network still unreachable
      }
    }
    if (!silent) error.value = describe(cause) + ' 暂无法确认终态，保留请求标识以供核对。'
    scheduleReconcilePoll(2800)
  } finally {
    if (current === generation) checkingTurn.value = false
  }
}

async function checkPending(): Promise<void> {
  pollAttempts = 0
  await reconcilePendingTurn(false)
}

async function load(): Promise<void> {
  stop()
  const current = generation
  loading.value = true
  try {
    if (!(await requireAuth())) {
      if (current === generation) {
        resetOwner()
        error.value = '请登录后查看对话。'
      }
      return
    }
    if (current !== generation) return
    if (owner !== auth.state.user?.id) {
      resetOwner()
      owner = auth.state.user?.id ?? null
    }
    ownerReady.value = true
    const intent = takeIntent('coach')
    if (intent && !draft.value && !pendingTurn.value) draft.value = intent.prompt

    postRuns.value = []
    void loadPostRuns(current)

    // Always bind to the single primary continuous conversation
    const primary = await service.defaultConversation()
    if (current !== generation) return
    selected.value = primary.id

    // Restore user-scoped pending turn if present
    if (!pendingTurn.value) {
      const stored = readPendingStorage()
      if (stored && stored.userId === owner && stored.conversationId === primary.id) {
        setPendingState(stored.conversationId, stored.turnId, 'pending_check')
      }
    }

    // Check server active_turn_id (also reconciles expired leases server-side)
    try {
      const timeline = await service.timeline(primary.id)
      if (current !== generation) return
      if (timeline.active_turn_id) {
        setPendingState(primary.id, timeline.active_turn_id, 'pending_check')
      } else if (pendingTurn.value) {
        // Reconcile stored pendingTurn once so terminal status & messages sync cleanly
        await readMessages(primary.id, current)
        if (current === generation) {
          loading.value = false
          await reconcilePendingTurn(true)
        }
        return
      }
    } catch {
      /* Fallback to reading messages directly */
    }

    await readMessages(primary.id, current)
    if (current !== generation) return
    if (pendingTurn.value) {
      loading.value = false
      error.value = '上一轮仍在处理或待核对，请勿重复发送。'
      await reconcilePendingTurn(true)
    } else {
      error.value = ''
    }
  } catch (cause: unknown) {
    if (current === generation) error.value = describe(cause)
  } finally {
    if (current === generation) loading.value = false
  }
}

async function more(): Promise<void> {
  if (loading.value || sending.value) return
  const current = generation
  loading.value = true
  try {
    await readMessages(selected.value, current, page + 1)
    if (current === generation) error.value = ''
  } catch (cause: unknown) {
    if (current === generation) error.value = describe(cause)
  } finally {
    if (current === generation) loading.value = false
  }
}

async function sendSuggested(messageId: string, question: SuggestedQuestion): Promise<void> {
  if (loading.value || isTurnLocked.value) return
  draft.value = question.question
  await sendWithOrigin({ message_id: messageId, question_id: question.id })
}

async function send(): Promise<void> {
  await sendWithOrigin()
}

async function retryFailed(): Promise<void> {
  if (!lastFailedText.value || isTurnLocked.value || loading.value) return
  draft.value = lastFailedText.value
  lastFailedText.value = ''
  error.value = ''
  await sendWithOrigin()
}

async function sendWithOrigin(followUp?: FollowUpRef): Promise<void> {
  if (loading.value || isTurnLocked.value || selected.value.length === 0 || draft.value.trim().length === 0) return
  const current = generation
  const text = draft.value.trim()
  const convId = selected.value
  const currentTurn = turnId()
  lastFailedText.value = text
  draft.value = ''
  error.value = ''
  preview.value = ''
  progress.value = { stage: 'QUEUED', sequence: 0, terminal: false, summary: [] }
  setPendingState(convId, currentTurn, 'processing')
  sending.value = true

  // Optimistic local user message so UI responds immediately
  const nextSeq = (history.value[history.value.length - 1]?.sequence_no ?? 0) + 1
  const localUserId = 'local-user-' + currentTurn
  history.value = history.value.concat([{
    id: localUserId,
    role: 'user',
    content: text,
    status: 'completed',
    sequence_no: nextSeq,
    warnings: [],
    limitations: [],
  }])
  await scrollLatest(true)

  try {
    const reportProgress = (value: Progress) => {
      if (current === generation && sending.value && pendingTurn.value === currentTurn) {
        progress.value = value.terminal ? null : value
      }
    }
    const operation = supportsStreaming()
      ? streamTurn(
          openStream,
          { token: () => auth.state.token, epoch: () => auth.epoch(), invalidate: () => { auth.invalidate(); platform.relaunch('/pages/auth/login') } },
          getApiBaseUrl(),
          convId,
          text,
          currentTurn,
          reportProgress,
          (answer) => {
            if (current !== generation) return
            preview.value = answer
            const now = Date.now()
            if (!userScrolledUp.value && now - lastStreamScrollAt > 120) {
              lastStreamScrollAt = now
              void scrollLatest(false)
            }
          },
          followUp,
        )
      : service.send(convId, text, currentTurn, reportProgress, followUp)
    sendCancel = () => operation.cancel()
    const result = await operation.promise
    if (current !== generation) return
    progress.value = null
    preview.value = ''
    const statusLower = (result.status || '').toLowerCase()
    const lifeLower = (result.lifecycle || '').toLowerCase()
    if (lifeLower === 'cancelled') {
      clearPendingState('cancelled')
      error.value = ''
    } else if (statusLower === 'completed') {
      clearPendingState('completed')
      lastFailedText.value = ''
      error.value = ''
    } else if (statusLower === 'failed') {
      clearPendingState('failed')
      error.value = '本轮回答未能完成，可重试发送。'
    } else {
      setPendingState(convId, currentTurn, 'pending_check')
      error.value = '服务端尚未返回明确终态，正在核对本轮状态。'
      scheduleReconcilePoll(1200)
    }
    await readMessages(convId, current)
  } catch (cause: unknown) {
    if (current !== generation) return
    sending.value = false
    progress.value = null
    preview.value = ''
    sendCancel = null
    // Explicit pre-stream HTTP rejections (400/401/403/422/429/503) did NOT reserve a turn
    if (cause instanceof ApiError && [400, 401, 403, 422, 429, 503].includes(cause.status)) {
      clearPendingState('failed')
      error.value = describe(cause)
      history.value = history.value.filter((item) => item.id !== localUserId)
      draft.value = text
      return
    }
    // Network drop / timeout / 409 / incomplete stream: NEVER deadlock, immediately reconcile with server
    setPendingState(convId, currentTurn, 'pending_check')
    error.value = describe(cause) + ' 正在核对服务端状态…'
    pollAttempts = 0
    await reconcilePendingTurn(true)
    return
  } finally {
    if (current === generation) {
      sending.value = false
      progress.value = null
      sendCancel = null
    }
  }
}

async function cancelTurn(): Promise<void> {
  if (!pendingTurn.value || cancelling.value) return
  const current = generation
  const turn = pendingTurn.value
  const convId = pendingConversation
  cancelling.value = true
  try {
    await service.cancelTurn(convId, turn)
    if (current !== generation || pendingTurn.value !== turn) return
    sendCancel?.()
    sendCancel = null
    sending.value = false
    clearPendingState('cancelled')
    error.value = ''
    await readMessages(convId, current)
  } catch {
    if (current === generation && pendingTurn.value === turn) {
      error.value = '暂时无法确认服务端是否已取消，请核对本轮状态。'
    }
  } finally {
    if (current === generation) cancelling.value = false
  }
}

function cancelWait(): void {
  sendCancel?.()
  sendCancel = null
  sending.value = false
  progress.value = null
  if (pendingTurn.value) {
    turnPhase.value = 'pending_check'
    error.value = '已停止本页等待，不代表服务端已停止。正在后台核对状态。'
    scheduleReconcilePoll(1500)
  }
}

const ownerReady = ref(false)
const contextOpen = ref(true)
const wideEnough = ref(false)
const contextVisible = computed(() => wideEnough.value && contextOpen.value)
// #ifdef H5
function sizeContext() {
  wideEnough.value = window.innerWidth >= 1024
  if (window.innerWidth < 1280) contextOpen.value = false
}
// #endif

function leaveCoach() {
  ownerReady.value = false
  // #ifdef H5
  window.removeEventListener('resize', sizeContext)
  // #endif
  // #ifdef MP-WEIXIN
  try { uni.offKeyboardHeightChange?.(onGlobalKeyboardHeight) } catch { /* ignore */ }
  // #endif
  hide()
}

onShow(() => {
  // #ifdef H5
  sizeContext()
  if (window.innerWidth >= 1280) contextOpen.value = true
  window.addEventListener('resize', sizeContext)
  // #endif
  // #ifdef MP-WEIXIN
  try { uni.onKeyboardHeightChange?.(onGlobalKeyboardHeight) } catch { /* ignore */ }
  // #endif
  void load()
})
onHide(leaveCoach)
onUnload(leaveCoach)
const navSwipe = tabSwipe('/pages/coach/index', (path) => platform.tab(path))
const themeClass = useTheme(true)
</script>

<style scoped>
.chat-shell {
  display: flex;
  flex-direction: column;
  height: 100%;
  background-color: var(--bg);
}
.coach-page-head { padding: 0 16px; flex-shrink: 0; }
.chat-head { display: flex; flex-direction: row; align-items: center; justify-content: space-between; min-height: 36px; gap: 8px; }
.coach-identity { display: flex; flex-direction: row; align-items: center; gap: 8px; }
.coach-badge-icon { width: 30px; height: 30px; border-radius: 10px; background-color: var(--soft); display: flex; align-items: center; justify-content: center; }
.chat-name { font-size: 16px; font-weight: 720; color: var(--ink); }
.chat-head-actions { display: flex; flex-direction: row; align-items: center; gap: 6px; }
.head-pill {
  margin: 0;
  padding: 0 11px;
  height: 30px;
  line-height: 30px;
  font-size: 12px;
  font-weight: 600;
  color: var(--a);
  background-color: var(--soft);
  border: 1px solid var(--rule);
  border-radius: 999px;
}
.ctx-toggle { display: none; }
/* #ifdef H5 */
@media (min-width: 1024px) {
  .ctx-toggle { display: inline-flex; align-items: center; }
}
/* #endif */

.chat-feed { flex: 1; min-height: 0; }
.feed-pad { padding: 14px 16px 28px; }

.coach-welcome {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 28px 10px 20px;
}
.welcome-emblem {
  width: 56px;
  height: 56px;
  border-radius: 18px;
  background-color: var(--soft);
  border: 1px solid var(--mid);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 14px;
}
.welcome-title { font-size: 24px; font-weight: 760; color: var(--ink); margin-bottom: 6px; }
.welcome-sub { font-size: 13.5px; color: var(--mut); margin-bottom: 18px; line-height: 20px; }
.starter-grid { width: 100%; max-width: 520px; display: flex; flex-direction: column; gap: 8px; }
/* #ifdef H5 */
@media (min-width: 768px) {
  .starter-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
}
/* #endif */
.starter {
  width: 100%;
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  margin: 0;
  padding: 12px 15px;
  border: 1px solid var(--edge);
  background-color: var(--wash);
  border-radius: 14px;
  text-align: left;
}
.starter-label { font-size: 13.5px; font-weight: 600; color: var(--ink); }
/* #ifdef H5 */
.starter:hover { background-color: var(--soft); border-color: var(--mid); }
/* #endif */

.post-run-card {
  padding: 14px 16px;
  margin-bottom: 12px;
  border-radius: 16px;
  background-color: var(--card-tint);
  border: 1px solid var(--mid);
}
.post-run-head { display: flex; flex-direction: row; align-items: center; justify-content: space-between; margin-bottom: 4px; }
.post-run-tag { font-size: 12px; font-weight: 680; color: var(--a); }
.post-run-km { font-size: 16px; color: var(--ink); }
.post-run-btn { margin-top: 8px; align-self: flex-start; line-height: 32px; font-size: 12.5px; padding: 0 12px; }

/* Message Bubbles */
.user-message {
  margin: 10px 0 14px auto;
  width: fit-content;
  max-width: 82%;
  padding: 11px 15px;
  border-radius: 18px 18px 5px 18px;
  background-color: var(--tint);
  border: 1px solid var(--mid);
  color: var(--ink);
  animation: mpRiseIn 0.22s var(--gl-curve) both;
}
.user-status { display: block; font-size: 11px; color: var(--dim); margin-bottom: 3px; }
.coach-message {
  background-color: var(--paper);
  border: 1px solid var(--edge);
  border-radius: 6px 20px 20px 20px;
  padding: 14px 16px;
  margin-bottom: 14px;
  box-shadow: var(--sh);
}
.system-message {
  margin: 8px 0 12px;
  padding: 10px 14px;
  border-radius: 12px;
  background-color: var(--wash);
  border: 1px solid var(--rule);
}
.coach-meta {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
}
.coach-meta-name { font-size: 12.5px; font-weight: 680; color: var(--ink); }
.meta-status { font-size: 11px; color: var(--dim); margin-left: auto; font-weight: 600; }
.meta-status.tone-accent { color: var(--a); }
.meta-status.tone-err { color: var(--err); }
.meta-status.tone-muted { color: var(--dim); }

.inline-progress {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 10px;
  padding: 4px 0;
}
.inline-progress-text { font-size: 13px; color: var(--a); font-weight: 600; }

.coach-warning {
  display: block;
  color: var(--warn);
  background-color: var(--tone-warning-bg);
  border-left: 3px solid var(--tone-warning-line);
  padding: 8px 10px;
  border-radius: 8px;
  margin: 8px 0 4px;
  font-size: 12.5px;
  line-height: 19px;
}
.msg-actions {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 12px;
  margin-top: 6px;
}
.copy-action {
  background: transparent;
  color: var(--dim);
  margin: 0;
  padding: 0;
  font-size: 11.5px;
  line-height: 26px;
  border: 0;
}
.more-messages {
  background: transparent;
  color: var(--a);
  font-size: 12.5px;
  font-weight: 600;
  margin: 0 auto 12px;
  line-height: 32px;
  border: 0;
}
.latest-anchor { height: 8px; width: 100%; }

/* Waveform progress */
.progress-card {
  display: inline-flex;
  flex-direction: row;
  align-items: center;
  gap: 12px;
  margin: 6px 0 14px;
  padding: 11px 16px;
  border-radius: 6px 18px 18px 18px;
  background-color: var(--soft);
  border: 1px solid var(--mid);
}
.wave-bars { display: flex; flex-direction: row; align-items: center; gap: 3px; height: 16px; }
.wave-bar { width: 3px; height: 8px; border-radius: 3px; background-color: var(--vivid); }
/* #ifdef H5 */
.wave-bar { animation: gl-wave 0.85s ease-in-out infinite; }
.wave-bar:nth-child(2) { animation-delay: 0.14s; }
.wave-bar:nth-child(3) { animation-delay: 0.28s; }
.wave-bar:nth-child(4) { animation-delay: 0.42s; }
@keyframes gl-wave { 0%, 100% { height: 5px; opacity: 0.4; } 50% { height: 16px; opacity: 1; } }
/* #endif */
.progress-copy { display: flex; flex-direction: column; }
.progress-title { font-size: 13px; font-weight: 700; color: var(--a); }

.status-banner { margin-top: 8px; }
.status-banner-actions {
  display: flex;
  flex-direction: row;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 8px;
}
.check-turn-btn { margin: 0; line-height: 34px; font-size: 12.5px; padding: 0 14px; }
.cancel-inline-btn { margin: 0; line-height: 34px; font-size: 12.5px; color: var(--err); }

/* Dedicated Composer Dock — sits strictly ABOVE FloatingTabBar when keyboard closed, above keyboard when open */
.composer-dock {
  position: relative;
  z-index: 30;
  flex-shrink: 0;
  background-color: var(--bg);
  border-top: 1px solid var(--rule);
  padding-top: 8px;
}
/* #ifdef MP-WEIXIN */
.composer-dock {
  padding-bottom: calc(84px + env(safe-area-inset-bottom));
}
.chat-shell.kb-open .composer-dock {
  padding-bottom: 6px;
}
/* #endif */
/* #ifdef H5 */
@media (max-width: 1023px) {
  .composer-dock {
    padding-bottom: calc(84px + env(safe-area-inset-bottom));
  }
  .chat-shell.kb-open .composer-dock {
    padding-bottom: 6px;
  }
}
@media (min-width: 1024px) {
  .composer-dock {
    padding-bottom: 8px;
  }
}
/* #endif */

.scroll-bottom-pill {
  position: absolute;
  top: -40px;
  left: 50%;
  transform: translateX(-50%);
  margin: 0;
  padding: 0 14px;
  height: 30px;
  line-height: 30px;
  border-radius: 999px;
  border: 1px solid var(--edge);
  background-color: var(--paper);
  color: var(--a);
  font-size: 12px;
  font-weight: 650;
  box-shadow: var(--sh);
  white-space: nowrap;
  z-index: 32;
  animation: mpPopIn 0.18s var(--gl-spring-snappy) both;
}
.scroll-bottom-pill:active {
  opacity: 0.86;
}
.composer {
  padding: 0 14px 4px;
  background-color: transparent;
}
.composer-pill {
  display: flex;
  flex-direction: row;
  align-items: flex-end;
  gap: 8px;
  min-height: 46px;
  padding: 5px 5px 5px 16px;
  border-radius: 24px;
  background-color: var(--paper);
  border: 1px solid var(--edge);
  box-shadow: var(--sh);
  transition: border-color var(--dur-fast, 180ms) ease, box-shadow var(--dur-fast, 180ms) ease;
}
/* #ifdef H5 */
.composer-pill:focus-within {
  border-color: var(--vivid);
  box-shadow: 0 0 0 3px var(--vivid-glow), var(--sh);
}
/* #endif */
.chat-input-wrap {
  flex: 1;
  min-width: 0;
  width: 100%;
  min-height: 36px;
  display: flex;
  align-items: center;
  padding: 7px 0;
  box-sizing: border-box;
}
.chat-input {
  display: block;
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  height: 22px;
  min-height: 22px;
  max-height: 96px;
  padding: 0;
  margin: 0;
  font-size: 14.5px;
  line-height: 22px;
  color: var(--ink);
  background: transparent;
  border: 0;
}
.stop-button {
  width: 36px;
  height: 36px;
  margin: 0;
  padding: 0;
  border-radius: 50%;
  border: 1px solid var(--err);
  background-color: var(--tone-danger-bg);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.stop-square {
  width: 11px;
  height: 11px;
  border-radius: 2px;
  background-color: var(--err);
}
.send-button {
  width: 36px;
  height: 36px;
  margin: 0;
  padding: 0;
  border-radius: 50%;
  border: 0;
  background-color: var(--vivid);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.send-button-disabled {
  background-color: var(--wash);
}
.pending-actions {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: flex-end;
  padding: 2px 4px 0;
}

/* Desktop H5 single-conversation layout override (no left thread rail) */
/* #ifdef H5 */
@media (min-width: 1024px) {
  #app .chat-shell {
    height: calc(100dvh - 64px);
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto minmax(0, 1fr) auto;
    column-gap: 16px;
    padding: 12px 24px 20px;
  }
  #app .chat-shell.has-context {
    grid-template-columns: minmax(0, 1fr) 292px;
  }
  #app .chat-shell .coach-page-head {
    grid-column: 1;
    grid-row: 1;
    background-color: var(--paper);
    border: 1px solid var(--edge);
    border-bottom: 1px solid var(--rule);
    border-radius: 20px 20px 0 0;
    padding: 10px 18px;
  }
  #app .chat-shell .chat-feed {
    grid-column: 1;
    grid-row: 2;
    height: 100%;
    background-color: var(--paper);
    border-left: 1px solid var(--edge);
    border-right: 1px solid var(--edge);
  }
  #app .chat-shell .composer-dock {
    grid-column: 1;
    grid-row: 3;
    background-color: var(--paper);
    border: 1px solid var(--edge);
    border-top: 1px solid var(--rule);
    border-radius: 0 0 20px 20px;
    padding: 12px 20px 10px;
  }
  #app .chat-shell .coach-facts {
    grid-column: 2;
    grid-row: 1 / 4;
    background-color: var(--paper);
    border-radius: 20px;
    border: 1px solid var(--edge);
    box-shadow: var(--sh);
    height: 100%;
    overflow: auto;
  }
}
/* #endif */
</style>
