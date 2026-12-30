<template>
  <div
    class="coach-chat-page gl-coach-workspace"
    :class="{
      'is-short-viewport': shortViewport,
      'has-context-rail': isDesktop && contextPanelOpen,
      'is-mobile-view': !isDesktop,
    }"
    :style="viewportStyle"
  >
    <!-- Primary Continuous Coach Chat Column -->
    <main class="chat-panel gl-coach-main">
      <!-- Desktop Workspace Header (Hidden on mobile so mobile has ONE single topbar) -->
      <header class="coach-chat-header gl-coach-head">
        <div class="gilo-heading">
          <GiloAvatar />
          <div class="gl-head-copy">
            <h1>和 Gilo 聊训练</h1>
            <p class="gilo-tagline">持续陪伴你的私人智能教练</p>
          </div>
        </div>

        <div class="gl-head-actions">
          <button
            type="button"
            class="gl-ctx-toggle"
            :class="{ 'is-active': contextPanelOpen }"
            :aria-expanded="contextPanelOpen"
            @click="contextPanelOpen = !contextPanelOpen"
          >
            <AppIcon name="pulse" :size="14" />
            <span>{{ contextPanelOpen ? '收起上下文' : '训练上下文' }}</span>
          </button>
        </div>
      </header>

      <GiloAutomationPanel
        class="gl-automation-wrap"
        :disabled="sending || startingPrompt"
        @analyze="startWithPrompt"
      />

      <!-- Contextual Entry Banner from Today/Training -->
      <section v-if="entryPrompt" class="context-entry gl-context-banner" aria-label="来自训练页面的问题">
        <div class="gl-context-banner__copy">
          <strong>带着当前训练问题继续聊</strong>
          <p>{{ entryPrompt }}</p>
          <small v-if="!shortViewport">仅填入输入框；发送后会重新读取当前训练事实，不会自动修改课表。</small>
        </div>
        <button
          type="button"
          class="gl-btn-primary gl-btn-xs"
          :disabled="sending || preparingEntry"
          @click="prepareContextConversation"
        >
          放入对话
        </button>
      </section>

      <!-- Loading state before primary conversation resolves -->
      <div v-if="!activeConversationId" class="empty-chat gl-empty-wrap">
        <div v-if="initializing" class="gl-skel-stack" style="width: 100%; max-width: 760px" aria-busy="true">
          <div class="gl-skeleton" style="height: 22px; width: 38%" />
          <div class="gl-skeleton" style="height: 76px; width: 88%" />
          <div class="gl-skeleton" style="height: 52px; width: 64%; align-self: flex-end" />
        </div>
        <GiloWelcome v-else :disabled="sending || startingPrompt" @select="startWithPrompt" />
      </div>

      <template v-else>
        <div
          ref="messageListRef"
          class="message-list gl-msg-stream"
          aria-live="polite"
          @scroll.passive="handleMessageScroll"
        >
          <div class="gl-msg-stream__inner">
            <div v-if="messagesLoading" class="message-loading gl-skel-stack">
              <div class="gl-skeleton" style="height: 22px; width: 40%" />
              <div class="gl-skeleton" style="height: 76px; width: 88%" />
              <div class="gl-skeleton" style="height: 52px; width: 65%; align-self: flex-end" />
            </div>

            <template v-else>
              <div v-if="nextBefore || browsingHistory" class="gl-stream-top-actions">
                <button
                  v-if="nextBefore"
                  type="button"
                  class="gl-btn-ghost gl-btn-xs"
                  :disabled="loadingOlder"
                  @click="loadOlder"
                >
                  {{ loadingOlder ? '加载中…' : '加载更早消息' }}
                </button>
                <button
                  v-if="browsingHistory"
                  type="button"
                  class="gl-btn-secondary gl-btn-xs"
                  @click="returnToLatest"
                >
                  返回最新
                </button>
              </div>

              <GiloWelcome v-if="!messages.length" :disabled="sending || startingPrompt" @select="startWithPrompt" />

              <TransitionGroup name="gl-msg-list" tag="div" class="message-turns">
                <article
                  v-for="(item, index) in messages"
                  :id="'coach-message-' + item.id"
                  :key="item.id"
                  class="chat-message"
                  :class="[item.role, { 'is-pending': isWorking(item) }]"
                >
                  <time
                    v-if="index === 0 || messageDate(item) !== messageDate(messages[index - 1])"
                    class="message-date"
                  >
                    {{ messageDate(item) }}
                  </time>

                  <span v-if="item.role !== 'user'" class="message-role">
                    <GiloAvatar v-if="item.role === 'assistant'" :active="isWorking(item)" />
                    <span>{{ item.role === 'assistant' ? 'Gilo · 洛教练' : '系统提示' }}</span>
                  </span>

                  <div class="message-bubble" :class="item.role === 'assistant' ? 'gl-coach-bubble' : 'gl-user-bubble'">
                    <CoachMessageBody
                      v-if="item.content && item.role === 'assistant'"
                      :content="item.content"
                      :annotations="visibleTerms(item.presentation)"
                    />
                    <p v-else-if="item.content" class="message-content">{{ item.content }}</p>

                    <div v-else-if="item.status === 'pending'" class="execution-card gl-glass gl-glass--frosted">
                      <div v-if="isWorking(item)" class="gilo-signal" aria-hidden="true">
                        <i /><i /><i /><i />
                      </div>
                      <span class="execution-current">{{ progressLabel(item.progress?.stage) }}</span>
                      <details v-if="item.progress?.summary?.length" class="execution-details">
                        <summary>查看已获取信息</summary>
                        <p v-for="summary in item.progress.summary" :key="summary.code">
                          {{ summary.message }}<template v-if="summary.count !== null && summary.count !== undefined">：{{ summary.count }} 条</template>
                        </p>
                      </details>
                    </div>

                    <p v-else class="message-state">
                      {{ item.lifecycle === 'cancelled' ? '本轮已停止，未保存模型回答。' : '本轮回复未能完成，可重试。' }}
                    </p>

                    <!-- Keep real high-risk warnings visible -->
                    <div v-if="item.role === 'assistant' && item.warnings.length" class="notice-list warning">
                      <p v-for="notice in item.warnings" :key="notice.code">{{ notice.message }}</p>
                    </div>

                    <!-- Structured response cards & proposals (knowledge_citation cards deduplicated into collapsed block below) -->
                    <CoachStructuredResponse
                      v-if="item.role === 'assistant' && item.status === 'completed'"
                      :presentation="item.presentation"
                      :hide-knowledge-blocks="true"
                      :disabled="sending || !!restoredTurn"
                      @question="sendSuggested(item.id, $event)"
                      @proposal="router.push({ path: '/adaptive-weekly-review', query: { proposal_id: String($event) } })"
                    />
                    <el-button
                      v-if="item.role === 'assistant' && item.status === 'completed' && item.plan_job_id"
                      type="primary" link
                      @click="router.push({ path: '/ai-plan', query: { job_id: String(item.plan_job_id) } })"
                    >查看训练计划草稿与进度</el-button>
                    <!-- Unified Collapsed Knowledge Evidence (deduplicated, default collapsed, smooth accordion) -->
                    <div v-if="item.role === 'assistant' && dedupedEvidence(item).length" class="gl-evidence-chain evidence-details">
                      <button
                        type="button"
                        class="gl-ev-trigger"
                        :aria-expanded="isEvidenceOpen(item.id)"
                        @click="toggleEvidence(item.id)"
                      >
                        <span>训练知识依据（{{ dedupedEvidence(item).length }}）</span>
                        <span class="gl-ev-caret" :class="{ 'is-open': isEvidenceOpen(item.id) }" aria-hidden="true">▾</span>
                      </button>
                      <div class="gl-accordion-body" :class="{ 'is-open': isEvidenceOpen(item.id) }">
                        <div class="gl-accordion-inner">
                          <div class="gl-ev-body">
                            <article
                              v-for="reference in dedupedEvidence(item)"
                              :key="evidenceKey(reference)"
                              class="gl-ev-ref"
                            >
                              <div class="gl-ev-ref__head">
                                <strong>{{ reference.title }}</strong>
                                <span v-if="reference.evidence_level" class="gl-badge gl-ev-level">
                                  {{ evidenceLevelLabel(reference.evidence_level) }}
                                </span>
                              </div>
                              <p v-if="reference.source_title || reference.section" class="gl-ev-ref__src">
                                {{ [reference.source_title, reference.section, reference.knowledge_version].filter(Boolean).join(' · ') }}
                              </p>
                              <p v-if="reference.excerpt" class="gl-ev-ref__excerpt">{{ reference.excerpt }}</p>
                              <p v-if="reference.doi" class="evidence-meta">DOI: {{ reference.doi }}</p>
                              <p v-if="reference.applicability_notes?.length" class="evidence-meta">
                                适用说明：{{ reference.applicability_notes.join('；') }}
                              </p>
                              <p v-if="reference.conflict_notices?.length" class="evidence-meta">
                                争议提示：{{ reference.conflict_notices.join('；') }}
                              </p>
                              <p v-if="reference.limitations?.length" class="evidence-meta">
                                参考范围：{{ reference.limitations.join('；') }}
                              </p>
                            </article>
                          </div>
                        </div>
                      </div>
                    </div>

                    <!-- Refined Action Toolbar -->
                    <div class="gl-msg-foot">
                      <button
                        v-if="item.role === 'assistant' && item.content"
                        type="button"
                        class="gl-msg-action"
                        @click="copyText(item.content)"
                      >
                        <AppIcon name="copy" :size="13" />
                        <span>复制</span>
                      </button>
                      <button
                        v-if="canRegenerate(item, index)"
                        type="button"
                        class="gl-msg-action"
                        :disabled="sending || !!restoredTurn"
                        @click="regenerateTurn(index)"
                      >
                        <AppIcon name="refresh" :size="13" />
                        <span>重新生成</span>
                      </button>
                      <button
                        v-if="item.role === 'user' && !item.id.startsWith('local-')"
                        class="gl-msg-action gl-msg-action--danger"
                        type="button"
                        :disabled="sending || !!restoredTurn"
                        @click="eraseTurn(item.id)"
                      >
                        <AppIcon name="trash" :size="13" />
                        <span>删除此轮</span>
                      </button>
                    </div>
                  </div>
                </article>
              </TransitionGroup>
            </template>
          </div>
        </div>

        <!-- Floating Liquid Glass Composer Dock -->
        <div class="gl-composer-dock">
          <Transition name="gl-pill-pop">
            <button
              v-if="userScrolledUp"
              type="button"
              class="gl-scroll-bottom-pill gl-glass gl-glass--frosted"
              @click="returnToBottom"
            >
              <span>{{ sending ? '↓ 有新回复 · 回到底部' : '↓ 回到底部' }}</span>
            </button>
          </Transition>
          <div v-if="restoredTurn" class="submit-error gl-err-strip">
            <span>上一轮回答尚在处理或待核对，请勿重复发送。</span>
            <button type="button" class="gl-btn-secondary gl-btn-xs" :disabled="checkingRestored" @click="checkRestoredTurn">
              {{ checkingRestored ? '核对中…' : '核对本轮状态与消息' }}
            </button>
          </div>
          <div v-else-if="submitError" class="submit-error gl-err-strip">
            <span>{{ submitError }}</span>
            <button v-if="retryPayload" type="button" class="gl-btn-secondary gl-btn-xs" @click="retryLastMessage">重试</button>
          </div>

          <section v-if="memoryDraft || memoryDeletion.length || memoryNotice" class="context-entry gl-memory-card" aria-live="polite">
            <div v-if="memoryDraft">
              <strong>{{ describeMemory(memoryDraft) }}</strong>
              <p>这是待确认的记忆{{ memoryDraft.kind.startsWith('GOAL_') ? '；不会更改正式训练目标' : '' }}。</p>
              <div class="gl-btn-row">
                <button type="button" class="gl-btn-primary gl-btn-xs" :disabled="memoryBusy" @click="saveChatMemory">确认保存</button>
                <button type="button" class="gl-btn-secondary gl-btn-xs" :disabled="memoryBusy" @click="editChatMemory">修改表达</button>
                <button type="button" class="gl-btn-ghost gl-btn-xs" :disabled="memoryBusy" @click="dismissChatMemory">不保存</button>
              </div>
            </div>
            <div v-else-if="memoryDeletion.length">
              <strong>选择要删除的记忆及其历史版本</strong>
              <div class="gl-btn-row gl-mt-2">
                <button
                  v-for="row in memoryDeletion"
                  :key="row.id"
                  type="button"
                  class="gl-btn-secondary gl-btn-xs"
                  :disabled="memoryBusy"
                  @click="forgetChatMemory(row.id)"
                >
                  {{ describeMemory(row) }}
                </button>
                <button type="button" class="gl-btn-ghost gl-btn-xs" :disabled="memoryBusy" @click="dismissChatMemory">取消</button>
              </div>
            </div>
            <p v-else>{{ memoryNotice }}</p>
          </section>

          <div class="gl-composer-chips">
            <button
              v-for="chip in quickChips"
              :key="chip"
              type="button"
              class="gl-composer-chip gl-glass gl-glass--frosted"
              :disabled="sending || !!restoredTurn"
              @click="draft = chip"
            >
              {{ chip }}
            </button>
          </div>

          <form
            class="composer gl-composer-glass gl-glass"
            :class="`gl-glass--${preference.glassTier}`"
            @submit.prevent="sendMessage"
          >
            <el-input
              v-model="draft"
              type="textarea"
              :autosize="{ minRows: 1, maxRows: 5 }"
              maxlength="4000"
              placeholder="问 Gilo：今天的训练、负荷或配速…"
              :disabled="sending || !!restoredTurn"
              aria-label="发送给 AI 教练的消息"
              class="gl-composer-el-input"
              @keydown="onComposerKeydown"
            />
            <div class="gl-composer-btns">
              <button
                v-if="pendingTurn || restoredTurn"
                type="button"
                class="gl-composer-stop"
                :disabled="cancelling"
                aria-label="停止本轮"
                title="停止本轮"
                @click="stopTurn"
              >
                <AppIcon name="stop" :size="13" />
              </button>
              <button
                type="submit"
                class="gl-composer-send"
                :disabled="!draft.trim() || sending || !!restoredTurn"
                aria-label="发送消息"
              >
                <AppIcon v-if="!sending" name="up" :size="17" :stroke-width="2.2" />
                <AppIcon v-else name="refresh" :size="16" class="gl-spin" />
              </button>
            </div>
          </form>
          <p class="gl-composer-disclaimer">仅供参考，不替代医疗诊断；Enter 发送，Shift + Enter 换行。</p>
        </div>
      </template>
    </main>

    <!-- Desktop Right Rail: On-demand Live Training Context -->
    <aside v-if="isDesktop && contextPanelOpen" class="gl-coach-rail gl-coach-rail--right" aria-label="实时训练上下文">
      <div class="gl-rail-head">
        <strong>实时训练上下文</strong>
        <button type="button" class="gl-icon-mini" aria-label="收起上下文面板" @click="contextPanelOpen = false">
          <AppIcon name="x" :size="15" />
        </button>
      </div>

      <div class="gl-rail-scroll gl-ctx-cards">
        <div class="gl-ctx-card">
          <small class="gl-ctx-label">今日计划 ({{ contextDate }})</small>
          <template v-if="contextWorkouts.length">
            <div v-for="w in contextWorkouts" :key="w.id" class="gl-ctx-workout">
              <strong>{{ w.planned_content }}</strong>
              <span>{{ w.planned_distance_km != null ? `${w.planned_distance_km} km` : '未设距离' }}<template v-if="w.target_pace_text"> · {{ w.target_pace_text }}</template></span>
            </div>
          </template>
          <p v-else class="gl-ctx-empty">今日暂无排定课表</p>
        </div>

        <div class="gl-ctx-card">
          <small class="gl-ctx-label">训练准备度</small>
          <template v-if="contextReadiness">
            <strong class="gl-ctx-val">{{ readinessLabel(contextReadiness.assessment.status) }}</strong>
            <p class="gl-ctx-empty">{{ contextReadiness.assessment.reasons_json?.[0] || '结合体感执行。' }}</p>
          </template>
          <p v-else class="gl-ctx-empty">暂无今日准备度评估。</p>
        </div>

        <div class="gl-ctx-card">
          <small class="gl-ctx-label">说明</small>
          <p class="gl-ctx-empty">仅供浏览参考，不会自动写入记忆；正式课表调整需由你确认后生效。</p>
        </div>
      </div>
    </aside>

    <!-- Mobile Training Context BottomSheet (triggered from unified ScrollHeader) -->
    <BottomSheet v-model="contextSheetOpen" title="实时训练上下文">
      <div class="gl-ctx-cards">
        <div class="gl-ctx-card">
          <small class="gl-ctx-label">今日计划 ({{ contextDate }})</small>
          <template v-if="contextWorkouts.length">
            <div v-for="w in contextWorkouts" :key="w.id" class="gl-ctx-workout">
              <strong>{{ w.planned_content }}</strong>
              <span>{{ w.planned_distance_km != null ? `${w.planned_distance_km} km` : '未设距离' }}<template v-if="w.target_pace_text"> · {{ w.target_pace_text }}</template></span>
            </div>
          </template>
          <p v-else class="gl-ctx-empty">今日暂无排定课表</p>
        </div>
        <div class="gl-ctx-card">
          <small class="gl-ctx-label">训练准备度</small>
          <template v-if="contextReadiness">
            <strong class="gl-ctx-val">{{ readinessLabel(contextReadiness.assessment.status) }}</strong>
            <p class="gl-ctx-empty">{{ contextReadiness.assessment.reasons_json?.[0] || '结合体感执行。' }}</p>
          </template>
          <p v-else class="gl-ctx-empty">暂无今日准备度评估。</p>
        </div>
        <div class="gl-ctx-card">
          <small class="gl-ctx-label">说明</small>
          <p class="gl-ctx-empty">建议仅供参考，正式课表调整需由你确认后生效。</p>
        </div>
      </div>
    </BottomSheet>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import {
  describeMemory,
  visibleTerms,
  type FollowUpRef,
  type MemoryCandidate,
  type MemoryRow,
  type SuggestedQuestion,
} from '@gaitlogic/shared'
import { AppIcon, BottomSheet, useBreakpoints, useTheme } from '@/design-system'
import { useCoachContextDrawer } from '@/composables/useCoachContextDrawer'
import { coachEntryPrompt, localDate } from '@/utils/coreExperience'
import { shouldSubmitCoachMessage } from '@/utils/coachKeyboard'
import { coachKnowledgeEvidenceDisplay } from '@/utils/coachAgentDisplay'
import CoachStructuredResponse from '@/components/coach/CoachStructuredResponse.vue'
import CoachMessageBody from '@/components/coach/CoachMessageBody.vue'
import GiloAvatar from '@/components/coach/GiloAvatar.vue'
import GiloWelcome from '@/components/coach/GiloWelcome.vue'
import GiloAutomationPanel from '@/components/coach/GiloAutomationPanel.vue'
import {
  cancelCoachTurn,
  eraseCoachMessage,
  getCoachAgentErrorMessage,
  getCoachConversationTurnStatus,
  getCoachTimeline,
  getDefaultCoachConversation,
  sendCoachConversationMessage,
} from '@/api/coachAgent'
import { listTodayWorkouts } from '@/api/plannedWorkouts'
import { getTodayReadiness } from '@/api/trainingReadiness'
import { getStoredToken } from '@/api/auth'
import type {
  CoachKnowledgeEvidenceLevel,
  CoachKnowledgeReference,
  CoachStoredMessage,
  CoachTurnProgress,
  CoachTurnStage,
} from '@/types/coachAgent'
import type { PlannedWorkout, TrainingReadinessToday, TrainingStatus } from '@/types/models'
import { confirmMemory, deleteMemory, fetchMemoryRows, previewMemory } from '@/api/runnerMemory'

const { isDesktop } = useBreakpoints()
const { preference } = useTheme()
const { contextSheetOpen } = useCoachContextDrawer()
const route = useRoute()
const router = useRouter()

const contextPanelOpen = ref(typeof window !== 'undefined' ? window.innerWidth >= 1280 : true)
const contextDate = ref(localDate())
const contextWorkouts = ref<PlannedWorkout[]>([])
const contextReadiness = ref<TrainingReadinessToday | null>(null)
const initializing = ref(true)

const quickChips = [
  '我今天该怎么跑？',
  '帮我总结最近 7 天的负荷趋势',
  '当前恢复状态适合上强度课吗？',
  '解释一下 M 配速和 T 配速的区别',
]

function isWorking(message: CoachStoredMessage) {
  return message.status === 'pending' && !message.progress?.terminal && !['COMPLETED', 'FAILED'].includes(message.progress?.stage || '')
}

function readinessLabel(status: TrainingStatus) {
  return { insufficient_data: '数据不足', normal: '状态稳定', watch: '关注恢复', reduce_load: '建议降负荷' }[status]
}

function evidenceKey(reference: CoachKnowledgeReference): string {
  return `${reference.document_id || ''}::${reference.section || ''}::${reference.source_id || ''}`
}

function dedupedEvidence(message: CoachStoredMessage): CoachKnowledgeReference[] {
  const seen = new Set<string>()
  const result: CoachKnowledgeReference[] = []
  for (const ref of message.evidence_refs || []) {
    const key = evidenceKey(ref)
    if (seen.has(key)) continue
    seen.add(key)
    result.push(ref)
  }
  return result
}

function evidenceLevelLabel(level?: CoachKnowledgeEvidenceLevel | string): string {
  if (!level) return ''
  const key = String(level)
  const fallback: Record<string, string> = {
    high: '高质量证据',
    moderate: '中等证据',
    low: '初步参考',
    expert: '专家共识',
  }
  return (
    coachKnowledgeEvidenceDisplay[key as CoachKnowledgeEvidenceLevel] ||
    fallback[key.toLowerCase()] ||
    key
  )
}

function canRegenerate(item: CoachStoredMessage, index: number): boolean {
  if (item.role !== 'assistant' || item.status === 'pending') return false
  // Only show regenerate on the latest assistant message with a preceding user message
  const lastAssistantIdx = [...messages.value]
    .map((m) => m.role === 'assistant')
    .lastIndexOf(true)
  if (index !== lastAssistantIdx) return false
  return Boolean(findPrecedingUserMessage(index))
}

function findPrecedingUserMessage(assistantIndex: number): CoachStoredMessage | null {
  for (let i = assistantIndex - 1; i >= 0; i--) {
    if (messages.value[i].role === 'user' && messages.value[i].content?.trim()) {
      return messages.value[i]
    }
  }
  return null
}

async function regenerateTurn(assistantIndex: number): Promise<void> {
  if (!activeConversationId.value || sending.value || restoredTurn.value) return
  const userMsg = findPrecedingUserMessage(assistantIndex)
  if (!userMsg?.content?.trim()) return
  await submit({ message: userMsg.content.trim(), turnId: turnId() })
}

async function copyText(text: string) {
  try {
    await navigator.clipboard?.writeText(text)
    ElMessage.success('已复制回答内容')
  } catch {
    /* ignore clipboard permission refusal */
  }
}

const messages = ref<CoachStoredMessage[]>([])
const activeConversationId = ref<string | null>(null)
const defaultId = ref<string | null>(null)
const nextBefore = ref<number | null>(null)
const loadingOlder = ref(false)
const browsingHistory = ref(false)
const pendingTurn = ref<{ conversation: string; turn: string } | null>(null)
const restoredTurn = ref<{ conversation: string; turn: string } | null>(null)
const checkingRestored = ref(false)
let restoreTimer: number | undefined
let activeStream: AbortController | null = null
let stoppedTurn: string | null = null
const cancelling = ref(false)
let historyGeneration = 0

const memoryDraft = ref<MemoryCandidate | null>(null)
const memoryDeletion = ref<MemoryRow[]>([])
const memoryNotice = ref('')
const memoryBusy = ref(false)
let memoryText = ''

function dismissChatMemory() {
  memoryDraft.value = null
  memoryDeletion.value = []
  memoryNotice.value = ''
  memoryText = ''
}
watch(activeConversationId, dismissChatMemory)
function editChatMemory() {
  draft.value = memoryText
  dismissChatMemory()
}
async function saveChatMemory() {
  if (!memoryDraft.value || memoryBusy.value) return
  const id = activeConversationId.value
  memoryBusy.value = true
  try {
    await confirmMemory(memoryDraft.value)
    if (id === activeConversationId.value) {
      dismissChatMemory()
      memoryNotice.value = '已保存。未改动正式训练计划。'
    }
  } catch {
    if (id === activeConversationId.value) {
      dismissChatMemory()
      memoryNotice.value = '未完成确认，可到记忆管理核对是否有待确认项。'
    }
  } finally {
    memoryBusy.value = false
  }
}
async function forgetChatMemory(id: number) {
  if (memoryBusy.value) return
  try {
    await ElMessageBox.confirm(
      '将永久删除这条长期记忆及其历史版本，源对话消息不受影响。确认删除吗？',
      '删除长期记忆',
      {
        type: 'warning',
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }
  const conversation = activeConversationId.value
  memoryBusy.value = true
  try {
    await deleteMemory(id)
    if (conversation === activeConversationId.value) {
      dismissChatMemory()
      memoryNotice.value = '已删除长期记忆；源对话未删除。'
    }
  } catch {
    if (conversation === activeConversationId.value) {
      dismissChatMemory()
      memoryNotice.value = '删除未完成，请到记忆管理核对。'
    }
  } finally {
    memoryBusy.value = false
  }
}

const messagesLoading = ref(false)
const sending = ref(false)
const startingPrompt = ref(false)
const draft = ref('')
const preparingEntry = ref(false)
const consumedEntry = ref<string | null>(null)
const proposalEntry = computed(() =>
  typeof route?.query.proposal_id === 'string' && /^[1-9]\d{0,15}$/.test(route.query.proposal_id)
    ? route.query.proposal_id
    : null,
)
const pendingProposalRef = ref<string | null>(null)
const entryKey = computed(() => JSON.stringify([route?.query.topic, route?.query.date, proposalEntry.value]))
const entryPrompt = computed(() =>
  consumedEntry.value === entryKey.value
    ? null
    : proposalEntry.value
      ? '请解释这份待确认训练调整方案，以及需要核对的条件。'
      : coachEntryPrompt(route?.query.topic, route?.query.date),
)
watch(entryKey, () => {
  consumedEntry.value = null
})

async function ensurePrimaryConversation(): Promise<string | null> {
  if (activeConversationId.value) return activeConversationId.value
  if (defaultId.value) {
    activeConversationId.value = defaultId.value
    return defaultId.value
  }
  const primary = await getDefaultCoachConversation()
  defaultId.value = primary.id
  activeConversationId.value = primary.id
  return primary.id
}

async function prepareContextConversation() {
  if (!entryPrompt.value || sending.value || preparingEntry.value) return
  const prompt = entryPrompt.value
  const key = entryKey.value
  preparingEntry.value = true
  try {
    if (draft.value.trim()) {
      try {
        await ElMessageBox.confirm('当前有未发送的问题，是否放弃并填入新问题？', '保留未发送内容', {
          confirmButtonText: '填入新问题',
          cancelButtonText: '继续编辑',
        })
      } catch {
        return
      }
    }
    const primaryId = await ensurePrimaryConversation()
    if (!primaryId) return
    pendingProposalRef.value = proposalEntry.value
    draft.value = prompt
    consumedEntry.value = key
    const query = { ...route.query }
    delete query.topic
    delete query.date
    delete query.proposal_id
    try {
      await router.replace({ path: route.path || '/coach', query, hash: route.hash })
    } catch {
      ElMessage.warning('问题已放入对话，但地址未更新；刷新后可能再次显示入口提示。')
    }
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    preparingEntry.value = false
  }
}

const submitError = ref('')
const retryPayload = ref<{ message: string; turnId: string; followUp?: FollowUpRef; proposalRef?: string } | null>(null)
const messageListRef = ref<HTMLElement | null>(null)
const viewportHeight = ref<number | null>(null)
const viewportWidth = ref(typeof window !== 'undefined' ? window.innerWidth : 1440)
const shortViewport = computed(() => viewportWidth.value <= 768 && viewportHeight.value !== null && viewportHeight.value < 550)
const viewportStyle = computed(() =>
  viewportHeight.value && !isDesktop.value
    ? { '--coach-viewport-height': `${viewportHeight.value}px` }
    : undefined,
)

function updateViewport() {
  viewportHeight.value = window.visualViewport?.height ?? window.innerHeight
  viewportWidth.value = window.innerWidth
}
function onComposerKeydown(event: KeyboardEvent) {
  if (shouldSubmitCoachMessage(event, window.innerWidth <= 768)) {
    event.preventDefault()
    void sendMessage()
  }
}

onMounted(() => {
  updateViewport()
  window.visualViewport?.addEventListener('resize', updateViewport)
  window.addEventListener('resize', updateViewport)
})
onBeforeUnmount(() => {
  window.visualViewport?.removeEventListener('resize', updateViewport)
  window.removeEventListener('resize', updateViewport)
})

let progressPollToken = 0

const progressLabels: Record<CoachTurnStage, string> = {
  QUEUED: '正在排队准备本轮分析',
  CONTEXT_LOADING: '正在准备对话上下文',
  FACTS_LOADING: '正在读取训练数据',
  FACTS_READY: '已获取训练事实，正在组织分析',
  GENERATING: '正在生成训练分析',
  VALIDATING: '正在核对回答',
  COMPLETED: '分析已完成',
  FAILED: '本轮分析未能完成',
}

function progressLabel(stage?: CoachTurnStage): string {
  return stage ? progressLabels[stage] : progressLabels.QUEUED
}

function turnId(): string {
  return crypto.randomUUID ? crypto.randomUUID().replace(/-/g, '') : `${Date.now()}_${Math.random().toString(36).slice(2)}`
}

async function loadMessages(id: string): Promise<void> {
  const generation = ++historyGeneration
  messagesLoading.value = true
  submitError.value = ''
  retryPayload.value = null
  let loaded = false
  try {
    const page = await getCoachTimeline(id)
    if (generation !== historyGeneration || activeConversationId.value !== id) return
    messages.value = page.items
    watchRestoredTurn(id, page.active_turn_id)
    nextBefore.value = page.next_before ?? null
    browsingHistory.value = false
    loaded = true
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    if (generation === historyGeneration) messagesLoading.value = false
  }
  if (loaded && activeConversationId.value === id) await scrollToBottom(true)
}

function watchRestoredTurn(id: string, turn?: string | null) {
  window.clearTimeout(restoreTimer)
  const hadRestored = Boolean(restoredTurn.value)
  restoredTurn.value = turn && !pendingTurn.value ? { conversation: id, turn } : null
  if (hadRestored && !restoredTurn.value) {
    submitError.value = ''
    retryPayload.value = null
  }
  if (restoredTurn.value) {
    restoreTimer = window.setTimeout(async () => {
      if (activeConversationId.value !== id || sending.value) return
      try {
        const page = await getCoachTimeline(id)
        if (activeConversationId.value !== id || sending.value) return
        if (!browsingHistory.value) {
          messages.value = page.items
          nextBefore.value = page.next_before ?? null
        }
        watchRestoredTurn(id, page.active_turn_id)
      } catch {
        if (activeConversationId.value === id) watchRestoredTurn(id, turn)
      }
    }, 1800)
  }
}

async function checkRestoredTurn(): Promise<void> {
  const target = restoredTurn.value
  if (!target || checkingRestored.value) return
  checkingRestored.value = true
  try {
    const status = await getCoachConversationTurnStatus(target.conversation, target.turn)
    if (activeConversationId.value !== target.conversation) return
    await loadMessages(target.conversation)
    if (status.progress.terminal || ['completed', 'failed', 'cancelled'].includes(status.message_status)) {
      restoredTurn.value = null
      submitError.value = status.message_status === 'failed' && status.lifecycle !== 'cancelled'
        ? '本轮回复未能完成，可重试。'
        : ''
    } else {
      ElMessage.info('服务端仍在处理中，请稍候再核对。')
    }
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    checkingRestored.value = false
  }
}

function messageDate(item: CoachStoredMessage): string {
  if (!item.completed_at) return item.created_at.slice(0, 10)
  const raw = item.completed_at
  const value = new Date(/(?:Z|[+-]\d\d:\d\d)$/.test(raw) ? raw : raw + 'Z')
  return Number.isNaN(value.valueOf()) ? '' : value.toLocaleDateString('zh-CN')
}

async function loadOlder(): Promise<void> {
  const id = activeConversationId.value
  const before = nextBefore.value
  const generation = historyGeneration
  const list = messageListRef.value
  if (!id || !before || !list || loadingOlder.value) return
  loadingOlder.value = true
  try {
    const page = await getCoachTimeline(id, before)
    if (historyGeneration !== generation || activeConversationId.value !== id) return
    const { scrollTop, scrollHeight } = list
    const included = new Set(messages.value.map((row) => row.id))
    messages.value = [...page.items.filter((row) => !included.has(row.id)), ...messages.value]
    nextBefore.value = page.next_before ?? null
    browsingHistory.value = true
    await nextTick()
    if (historyGeneration === generation) list.scrollTop = scrollTop + list.scrollHeight - scrollHeight
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    loadingOlder.value = false
  }
}

function returnToLatest() {
  if (activeConversationId.value) void loadMessages(activeConversationId.value)
}

async function stopTurn() {
  const target = pendingTurn.value || restoredTurn.value
  if (!target || cancelling.value) return
  cancelling.value = true
  try {
    const result = await cancelCoachTurn(target.conversation, target.turn)
    if (result.lifecycle === 'cancelled') {
      if (pendingTurn.value?.turn === target.turn && pendingTurn.value.conversation === target.conversation) {
        stoppedTurn = target.turn
        activeStream?.abort()
      } else if (activeConversationId.value === target.conversation) {
        await loadMessages(target.conversation)
      }
      ElMessage.info('已停止本轮；远端是否停止推理未知。')
    }
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    cancelling.value = false
  }
}

async function eraseTurn(messageId: string) {
  const id = activeConversationId.value
  if (!id || sending.value || restoredTurn.value) return
  try {
    await ElMessageBox.confirm('删除这一轮问题和回答，并清除本会话已保存的历史摘录。训练记录和长期记忆不受影响。', '删除此轮', {
      type: 'warning',
    })
    if (activeConversationId.value !== id) return
    await eraseCoachMessage(id, messageId)
    await loadMessages(id)
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(getCoachAgentErrorMessage(error))
  }
}

async function startWithPrompt(prompt: string): Promise<void> {
  if (startingPrompt.value || sending.value) return
  startingPrompt.value = true
  try {
    const id = await ensurePrimaryConversation()
    if (!id) return
    draft.value = prompt
    await sendMessage()
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    startingPrompt.value = false
  }
}

async function sendMessage(): Promise<void> {
  const message = draft.value.trim()
  if (!message || !activeConversationId.value || sending.value || memoryBusy.value || restoredTurn.value) return
  if (browsingHistory.value) {
    const target = activeConversationId.value
    await loadMessages(target)
    if (activeConversationId.value !== target || sending.value) return
  }
  dismissChatMemory()
  if (message.length <= 200 && /^(?:请)?记住|^(?:请)?忘掉|^(?:我)?这周|^以后(?:周|每周|目标)|^我考虑跑|^我不准备跑/.test(message)) {
    const id = activeConversationId.value
    memoryBusy.value = true
    try {
      if (/^(?:请)?忘掉/.test(message)) {
        const state = await fetchMemoryRows()
        if (id !== activeConversationId.value) return
        const kind = /阈值|课型|间歇|节奏|坡跑/.test(message)
          ? 'SESSION_FORMAT'
          : /临时|这周/.test(message)
            ? 'TEMP_REST_DAY'
            : /休息日/.test(message)
              ? 'REST_DAY'
              : /详略|回答/.test(message)
                ? 'ANSWER_DETAIL'
                : null
        memoryDeletion.value = state.items.filter((item) => item.status === 'active' && (!kind || item.kind === kind))
        if (!memoryDeletion.value.length) memoryNotice.value = '没有可删除的有效记忆。'
        draft.value = ''
        return
      }
      const candidate = await previewMemory(message)
      if (id !== activeConversationId.value) return
      if (candidate) {
        memoryText = message
        memoryDraft.value = candidate
        draft.value = ''
        return
      }
    } catch {
      if (id !== activeConversationId.value) return
      if (/^(?:请)?(?:记住|忘掉)/.test(message)) {
        memoryNotice.value = '记忆功能暂不可用，没有写入或删除。'
        return
      }
    } finally {
      memoryBusy.value = false
    }
  }
  const payload = { message, turnId: turnId(), proposalRef: pendingProposalRef.value || undefined }
  pendingProposalRef.value = null
  draft.value = ''
  await submit(payload)
}

async function sendSuggested(messageId: string, question: SuggestedQuestion): Promise<void> {
  if (sending.value || restoredTurn.value || startingPrompt.value) return
  startingPrompt.value = true
  try {
    const primary = await ensurePrimaryConversation()
    if (primary && !restoredTurn.value && !sending.value) {
      await submit({ message: question.question, turnId: turnId(), followUp: { message_id: messageId, question_id: question.id } })
    }
  } finally {
    startingPrompt.value = false
  }
}

async function retryLastMessage(): Promise<void> {
  if (retryPayload.value && !sending.value) await submit(retryPayload.value, true)
}

function stopProgressPolling(): void {
  progressPollToken += 1
}

function queuedProgress(): CoachTurnProgress {
  return { stage: 'QUEUED', sequence: 0, summary: [], terminal: false }
}

function showOptimisticTurn(payload: { message: string; turnId: string }, retry: boolean): string {
  const localAssistantId = `pending-${payload.turnId}`
  if (retry) {
    const failedIndex = [...messages.value]
      .map((item) => item.role === 'assistant' && item.status === 'failed')
      .lastIndexOf(true)
    if (failedIndex >= 0) {
      messages.value[failedIndex] = {
        ...messages.value[failedIndex],
        content: null,
        status: 'pending',
        progress: queuedProgress(),
      }
      return messages.value[failedIndex].id
    }
  }
  const timestamp = new Date().toISOString()
  const nextSequence = Math.max(0, ...messages.value.map((item) => item.sequence_no)) + 1
  messages.value.push(
    {
      id: `local-user-${payload.turnId}`,
      role: 'user',
      content: payload.message,
      status: 'completed',
      sequence_no: nextSequence,
      evidence_refs: [],
      created_at: timestamp,
      warnings: [],
      limitations: [],
      tool_calls: [],
    },
    {
      id: localAssistantId,
      role: 'assistant',
      content: null,
      status: 'pending',
      sequence_no: nextSequence + 1,
      evidence_refs: [],
      created_at: timestamp,
      warnings: [],
      limitations: [],
      tool_calls: [],
      progress: queuedProgress(),
    },
  )
  void scrollToBottom(true)
  return localAssistantId
}

function applyProgress(localAssistantId: string, progress: CoachTurnProgress): void {
  const index = messages.value.findIndex((item) => item.id === localAssistantId)
  if (index >= 0) messages.value[index] = { ...messages.value[index], progress }
}

async function pollTurnProgress(
  conversationId: string,
  clientTurnId: string,
  localAssistantId: string,
): Promise<void> {
  const token = ++progressPollToken
  let delayMs = 700
  while (token === progressPollToken && activeConversationId.value === conversationId) {
    try {
      const status = await getCoachConversationTurnStatus(conversationId, clientTurnId)
      if (token !== progressPollToken || activeConversationId.value !== conversationId) return
      applyProgress(localAssistantId, status.progress)
      if (status.progress.terminal || status.message_status !== 'pending') return
    } catch {
      /* reservation race */
    }
    await new Promise<void>((resolve) => window.setTimeout(resolve, delayMs))
    delayMs = Math.min(2000, Math.round(delayMs * 1.35))
  }
}

async function submit(
  payload: { message: string; turnId: string; followUp?: FollowUpRef; proposalRef?: string },
  retry = false,
): Promise<void> {
  if (!activeConversationId.value) return
  const conversationId = activeConversationId.value
  sending.value = true
  pendingTurn.value = { conversation: conversationId, turn: payload.turnId }
  submitError.value = ''
  retryPayload.value = null
  const localAssistantId = showOptimisticTurn(payload, retry)
  const controller = new AbortController()
  activeStream = controller
  void pollTurnProgress(conversationId, payload.turnId, localAssistantId)
  try {
    let stageSequence = 0
    const result = await sendCoachConversationMessage(conversationId, payload.message, payload.turnId, {
      signal: controller.signal,
      followUp: payload.followUp,
      proposalRef: payload.proposalRef,
      onAnswer: (content) => {
        if (activeConversationId.value !== conversationId || controller.signal.aborted) return
        const row = messages.value.find((item) => item.id === localAssistantId)
        if (row) {
          row.content = content
          if (!userScrolledUp.value) void scrollToBottom()
        }
      },
      onStage: (stage, summary) => {
        if (activeConversationId.value !== conversationId || controller.signal.aborted) return
        if (!stageSequence) stopProgressPolling()
        const current = messages.value.find((row) => row.id === localAssistantId)?.progress
        if (current && current.sequence > stageSequence) stageSequence = current.sequence
        applyProgress(localAssistantId, { stage, summary, sequence: ++stageSequence, terminal: false })
      },
    })
    if (activeConversationId.value === conversationId && !browsingHistory.value) await loadMessages(conversationId)
    if (result.status !== 'completed' && result.lifecycle !== 'cancelled') {
      submitError.value = '本轮教练回复未完成，原问题已安全保存。'
      retryPayload.value = payload
    }
  } catch (error) {
    if (stoppedTurn === payload.turnId) {
      if (activeConversationId.value === conversationId && !browsingHistory.value) await loadMessages(conversationId)
      return
    }
    submitError.value = getCoachAgentErrorMessage(error)
    retryPayload.value = payload
    stopProgressPolling()
    try {
      const status = await getCoachConversationTurnStatus(conversationId, payload.turnId)
      if (activeConversationId.value === conversationId && !browsingHistory.value) {
        pendingTurn.value = null
        await loadMessages(conversationId)
        if (status.message_status === 'completed' || status.lifecycle === 'cancelled') {
          retryPayload.value = null
          submitError.value = ''
          return
        }
        if (!status.progress.terminal) {
          retryPayload.value = null
          submitError.value = '连接已中断，正在核对本轮服务端状态。'
          watchRestoredTurn(conversationId, payload.turnId)
          return
        }
        return
      }
    } catch {
      /* preserve retry payload */
    }
    const pending = messages.value.find((item) => item.id === localAssistantId)
    if (pending) {
      pending.status = 'failed'
      pending.progress = {
        ...pending.progress,
        stage: 'FAILED',
        sequence: (pending.progress?.sequence || 0) + 1,
        summary: pending.progress?.summary || [],
        terminal: true,
      }
    }
  } finally {
    stopProgressPolling()
    if (activeStream === controller) activeStream = null
    if (stoppedTurn === payload.turnId) stoppedTurn = null
    pendingTurn.value = null
    sending.value = false
  }
}

const userScrolledUp = ref(false)
const expandedEvidenceIds = ref<Set<string>>(new Set())

function isEvidenceOpen(id: string): boolean {
  return expandedEvidenceIds.value.has(id)
}

function toggleEvidence(id: string): void {
  const next = new Set(expandedEvidenceIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expandedEvidenceIds.value = next
}

function handleMessageScroll(): void {
  const el = messageListRef.value
  if (!el) return
  userScrolledUp.value = el.scrollHeight - el.scrollTop - el.clientHeight > 96
}

async function scrollToBottom(force = false): Promise<void> {
  if (!force && userScrolledUp.value) return
  await nextTick()
  if (messageListRef.value) {
    messageListRef.value.scrollTop = messageListRef.value.scrollHeight
    if (force) userScrolledUp.value = false
  }
}

function returnToBottom(): void {
  userScrolledUp.value = false
  if (messageListRef.value) {
    messageListRef.value.scrollTo?.({ top: messageListRef.value.scrollHeight, behavior: 'smooth' })
  }
}

async function loadContextSummary() {
  if (!getStoredToken()) return
  try {
    contextWorkouts.value = await listTodayWorkouts(contextDate.value)
  } catch {
    contextWorkouts.value = []
  }
  try {
    contextReadiness.value = await getTodayReadiness()
  } catch {
    contextReadiness.value = null
  }
}

onMounted(async () => {
  void loadContextSummary()
  initializing.value = true
  try {
    const primary = await getDefaultCoachConversation()
    defaultId.value = primary.id
    activeConversationId.value = primary.id
    await loadMessages(primary.id)
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    initializing.value = false
  }
})

onBeforeUnmount(() => {
  stopProgressPolling()
  activeStream?.abort()
  window.clearTimeout(restoreTimer)
  activeConversationId.value = null
})
</script>

<style scoped>
.gl-coach-workspace {
  height: 100%;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
  padding: 8px 22px 16px;
  overflow: hidden;
}

@media (min-width: 1024px) {
  .gl-coach-workspace {
    grid-template-columns: minmax(0, 1fr);
  }
  .gl-coach-workspace.has-context-rail {
    grid-template-columns: minmax(0, 1fr) 304px;
  }
  .gl-coach-main {
    grid-column: 1;
    grid-row: 1;
  }
  .gl-coach-rail--right {
    grid-column: 2;
    grid-row: 1;
  }
}

/* Desktop Right Context Rail */
.gl-coach-rail {
  min-height: 0;
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-lg);
  border: 1px solid var(--edge);
  background: var(--paper);
  box-shadow: inset 0 1px 0 var(--hi), var(--sh);
  overflow: hidden;
}

.gl-rail-head {
  padding: 14px 16px;
  border-bottom: 1px solid var(--rule);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 13.5px;
  color: var(--ink);
  flex-shrink: 0;
}

.gl-rail-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 12px;
}

/* Main Center Chat Column */
.gl-coach-main {
  min-height: 0;
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-lg);
  border: 1px solid var(--edge);
  background: var(--paper);
  box-shadow: inset 0 1px 0 var(--hi), var(--sh);
  overflow: hidden;
  position: relative;
}

.gl-coach-head {
  padding: 12px 20px;
  min-height: 64px;
  border-bottom: 1px solid var(--rule);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-shrink: 0;
}

.gilo-heading {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}

.gl-head-copy {
  min-width: 0;
}

.gl-head-copy h1 {
  margin: 0;
  font-size: 16.5px;
  font-weight: 740;
  color: var(--ink);
  line-height: 1.25;
}

.gilo-tagline {
  margin: 2px 0 0;
  font-size: 12px;
  color: var(--dim);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.gl-head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.gl-icon-mini {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  border: 0;
  background: var(--wash);
  color: var(--mut);
  display: grid;
  place-items: center;
  cursor: pointer;
}

.gl-icon-mini:hover {
  color: var(--ink);
  background: var(--tint);
}

.gl-ctx-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 13px;
  border-radius: 999px;
  border: 1px solid var(--rule);
  background: var(--wash);
  color: var(--mut);
  font-size: 12.5px;
  font-weight: 620;
  cursor: pointer;
  white-space: nowrap;
  transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease, border-color var(--dur-fast) ease;
}

.gl-ctx-toggle.is-active {
  background: var(--soft);
  color: var(--a);
  border-color: color-mix(in srgb, var(--vivid) 28%, var(--edge));
}

.gl-automation-wrap {
  /* spacing managed by GiloAutomationPanel itself */
}

.gl-context-banner {
  margin: 10px 20px 0;
  padding: 12px 15px;
  border-radius: 14px;
  background: var(--soft);
  border: 1px solid color-mix(in srgb, var(--vivid) 26%, var(--edge));
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.gl-context-banner__copy {
  flex: 1 1 220px;
  min-width: 0;
}

.gl-context-banner strong {
  font-size: 13px;
  color: var(--ink);
}

.gl-context-banner p {
  margin: 2px 0;
  font-size: 13px;
  color: var(--ink);
}

.gl-context-banner small {
  font-size: 11.5px;
  color: var(--mut);
}

/* Scrollable Message Stream */
.gl-empty-wrap {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  align-items: safe center;
  justify-content: center;
  padding: 20px 24px 170px;
}

.gl-msg-stream {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 20px 24px 236px;
  overscroll-behavior: contain;
}

.gl-msg-stream__inner {
  max-width: 820px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
}

.gl-stream-top-actions {
  display: flex;
  justify-content: center;
  gap: 8px;
  margin-bottom: 12px;
}

.gl-skel-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 20px 0;
}

.message-turns {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.chat-message {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.chat-message.user {
  align-items: flex-end;
}

.message-date {
  align-self: center;
  font-size: 11.5px;
  color: var(--dim);
  padding: 3px 11px;
  border-radius: 999px;
  background: var(--wash);
  margin: 4px 0 6px;
}

.message-role {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12.5px;
  font-weight: 680;
  color: var(--mut);
}

.gl-user-bubble {
  max-width: 78%;
  padding: 12px 17px;
  border-radius: 20px 20px 6px 20px;
  background: color-mix(in srgb, var(--vivid) 14%, var(--paper));
  border: 1px solid color-mix(in srgb, var(--vivid) 24%, transparent);
  color: var(--ink);
  font-size: 14.5px;
  line-height: 1.7;
  box-shadow: 0 2px 10px color-mix(in srgb, var(--vivid) 8%, transparent);
}

.gl-coach-bubble {
  max-width: 100%;
  padding: 16px 20px 14px;
  border-radius: 8px 22px 22px 22px;
  background: var(--wash);
  border: 1px solid var(--edge);
  color: var(--ink);
  box-shadow: 0 2px 12px rgba(15, 26, 42, 0.04);
}

.message-content {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.message-state {
  margin: 0;
  font-size: 13.5px;
  color: var(--mut);
}

/* Streaming Waveform Card */
.execution-card {
  display: inline-flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 15px;
  border-radius: 14px;
}

.gilo-signal {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  height: 16px;
}

.gilo-signal i {
  display: block;
  width: 3px;
  height: 14px;
  border-radius: 3px;
  background: var(--vivid);
  animation: gl-wave-pulse 0.85s ease-in-out infinite;
}

.gilo-signal i:nth-child(2) { animation-delay: 0.14s; }
.gilo-signal i:nth-child(3) { animation-delay: 0.28s; }
.gilo-signal i:nth-child(4) { animation-delay: 0.42s; }

.execution-current {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
}

.execution-details summary {
  cursor: pointer;
  font-size: 12px;
  color: var(--mut);
}

/* Unified Collapsed Knowledge Reference Accordion */
.gl-evidence-chain {
  margin-top: 14px;
  border-top: 1px solid var(--rule);
}

.gl-ev-trigger {
  width: 100%;
  border: 0;
  background: transparent;
  cursor: pointer;
  padding: 10px 2px;
  font-size: 12.5px;
  font-weight: 650;
  color: var(--mut);
  display: flex;
  align-items: center;
  justify-content: space-between;
  transition: color var(--dur-fast) ease;
}

.gl-ev-trigger:hover {
  color: var(--ink);
}

.gl-ev-caret {
  font-size: 11px;
  transition: transform var(--dur-base) var(--curve);
}

.gl-ev-caret.is-open {
  transform: rotate(180deg);
}

.gl-scroll-bottom-pill {
  position: absolute;
  top: -42px;
  left: 50%;
  transform: translateX(-50%);
  border-radius: 999px;
  padding: 6px 14px;
  font-size: 12px;
  font-weight: 650;
  color: var(--a);
  background-color: var(--sheet);
  cursor: pointer;
  white-space: nowrap;
  z-index: 6;
  pointer-events: auto;
  transition: transform var(--dur-micro) var(--curve), border-color var(--dur-fast) ease;
}

.gl-scroll-bottom-pill:active {
  transform: translateX(-50%) scale(0.95);
}

.gl-ev-body {
  display: grid;
  gap: 8px;
  padding: 2px 0 10px;
}

.gl-ev-ref {
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px solid var(--rule);
  background: var(--paper);
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--mut);
}

.gl-ev-ref__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.gl-ev-ref__head strong {
  color: var(--ink);
  font-size: 13px;
}

.gl-ev-level {
  padding: 2px 8px;
  font-size: 11px;
}

.gl-ev-ref__src {
  margin: 3px 0 0;
  font-size: 11.5px;
  color: var(--dim);
}

.gl-ev-ref__excerpt {
  margin: 6px 0 0;
  color: var(--ink);
  font-size: 12.5px;
  line-height: 1.62;
}

.evidence-meta {
  margin: 4px 0 0;
  font-size: 11.5px;
  color: var(--dim);
}

.notice-list.warning {
  margin-top: 10px;
  padding: 10px 13px;
  border-radius: 12px;
  background: var(--warn-bg);
  border: 1px solid var(--warn-border);
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--warn);
}

.notice-list.warning p {
  margin: 0;
}

/* Message Action Toolbar */
.gl-msg-foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid color-mix(in srgb, var(--rule) 65%, transparent);
}

.gl-msg-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 28px;
  padding: 0 9px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  font-size: 12px;
  font-weight: 560;
  color: var(--mut);
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease, transform var(--dur-instant) var(--curve);
}

.gl-msg-action:hover:not(:disabled) {
  background: var(--paper);
  color: var(--a);
}

.gl-msg-action--danger:hover:not(:disabled) {
  color: var(--err);
  background: var(--err-bg);
}

.gl-msg-action:active:not(:disabled) {
  transform: scale(0.95);
}

.gl-msg-action:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

/* Floating Liquid Glass Composer Dock */
.gl-composer-dock {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  padding: 20px 22px 14px;
  max-width: 868px;
  margin: 0 auto;
  background: linear-gradient(to top, var(--paper) 64%, color-mix(in srgb, var(--paper) 82%, transparent) 84%, transparent 100%);
  pointer-events: none;
  z-index: 6;
}

.gl-composer-dock > * {
  pointer-events: auto;
}

.gl-err-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 12px;
  margin-bottom: 8px;
  border-radius: 12px;
  background: var(--err-bg);
  border: 1px solid color-mix(in srgb, var(--err) 30%, transparent);
  color: var(--err);
  font-size: 12.5px;
}

.gl-memory-card {
  margin-bottom: 8px;
  padding: 11px 13px;
  border-radius: 14px;
  background: var(--paper);
  border: 1px solid color-mix(in srgb, var(--vivid) 30%, var(--edge));
  box-shadow: var(--sh);
  font-size: 12.5px;
}

.gl-memory-card p {
  margin: 4px 0 8px;
  color: var(--mut);
}

.gl-composer-chips {
  display: flex;
  gap: 7px;
  overflow-x: auto;
  scrollbar-width: none;
  padding: 2px 8px 6px;
  mask-image: linear-gradient(90deg, transparent 0%, #000 10px, #000 calc(100% - 28px), transparent 100%);
  -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 10px, #000 calc(100% - 28px), transparent 100%);
}

.gl-composer-chips::-webkit-scrollbar {
  display: none;
}

.gl-composer-chip {
  flex-shrink: 0;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 560;
  color: var(--ink);
  cursor: pointer;
  white-space: nowrap;
  transition: transform var(--dur-instant) var(--curve), border-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.gl-composer-chip:hover:not(:disabled) {
  border-color: var(--mid);
  color: var(--a);
  transform: translateY(-1px);
}

.gl-composer-glass {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 8px 8px 8px 16px;
  border-radius: 26px;
  background-color: var(--glass);
  transition: border-color var(--dur-fast) ease, box-shadow var(--dur-base) var(--curve);
}

.gl-composer-glass:focus-within {
  border-color: color-mix(in srgb, var(--vivid) 42%, var(--edge));
  box-shadow:
    inset 0 1px 1px var(--hi),
    0 0 0 3px var(--vivid-glow),
    0 12px 32px rgba(8, 14, 24, 0.16);
}

.gl-composer-el-input {
  flex: 1;
  min-width: 0;
}

.gl-composer-el-input :deep(.el-textarea__inner) {
  background: transparent !important;
  box-shadow: none !important;
  border: 0 !important;
  padding: 5px 0 !important;
  font-size: 14.5px;
  line-height: 24px;
  color: var(--ink);
  resize: none;
}

.gl-composer-el-input :deep(.el-textarea__inner::placeholder) {
  color: var(--dim);
}

.gl-composer-btns {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.gl-composer-send,
.gl-composer-stop {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 0;
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: transform var(--dur-instant) var(--spring), background-color var(--dur-fast) ease;
}

.gl-composer-send {
  background: var(--vivid);
  color: var(--on);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.28), 0 4px 12px var(--vivid-glow);
}

.gl-composer-send:hover:not(:disabled) {
  transform: scale(1.06);
}

.gl-composer-send:active:not(:disabled) {
  transform: scale(0.92);
}

.gl-composer-send:disabled {
  background: var(--wash);
  color: var(--dim);
  box-shadow: none;
  cursor: not-allowed;
}

.gl-composer-stop {
  background: var(--err-bg);
  color: var(--err);
  border: 1px solid color-mix(in srgb, var(--err) 30%, transparent);
}

.gl-composer-disclaimer {
  margin: 5px 0 0;
  text-align: center;
  font-size: 11px;
  color: var(--dim);
}

/* Context Cards */
.gl-ctx-cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.gl-ctx-card {
  padding: 12px 13px;
  border-radius: 14px;
  background: var(--wash);
  border: 1px solid var(--rule);
}

.gl-ctx-label {
  display: block;
  font-size: 11px;
  font-weight: 700;
  color: var(--a);
  margin-bottom: 6px;
}

.gl-ctx-workout {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
  color: var(--ink);
}

.gl-ctx-workout + .gl-ctx-workout {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--rule);
}

.gl-ctx-workout span {
  font-size: 12px;
  color: var(--mut);
}

.gl-ctx-val {
  display: block;
  font-size: 15px;
  color: var(--ink);
  margin-bottom: 4px;
}

.gl-ctx-empty {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--mut);
}

.gl-btn-xs {
  min-height: 29px;
  padding: 0 11px;
  font-size: 12px;
  border-radius: 9px;
}

.gl-btn-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.gl-mt-2 { margin-top: 8px; }

/* Mobile Layout (320-1023px): SINGLE merged topbar, keyboard-aware, safe above floating MobileTabBar */
@media (max-width: 1023px) {
  .gl-coach-workspace {
    padding: 0;
    gap: 0;
    height: 100%;
    max-height: calc(var(--coach-viewport-height, 100dvh) - var(--mobile-topbar-h) - var(--safe-top) - 6px);
  }

  .gl-coach-main {
    border-radius: 0;
    border: 0;
    box-shadow: none;
    background: transparent;
  }

  /* Merge duplicate mobile header: global ScrollHeader already displays Gilo 教练 + 训练上下文 */
  .gl-coach-head {
    display: none;
  }

  .gl-automation-wrap {
    /* spacing managed by GiloAutomationPanel itself */
  }

  .gl-context-banner {
    margin: 8px 12px 0;
    padding: 10px 12px;
  }

  .gl-empty-wrap {
    align-items: flex-start;
    padding: 14px 12px calc(var(--mobile-dock-h) + var(--safe-bottom) + 160px);
  }

  .gl-msg-stream {
    padding: 12px 12px calc(var(--mobile-dock-h) + var(--safe-bottom) + 216px);
  }

  .gl-user-bubble {
    max-width: 88%;
    font-size: 14px;
    padding: 11px 14px;
  }

  .gl-coach-bubble {
    background: var(--paper);
    box-shadow: var(--sh);
    padding: 14px 15px 12px;
    border-radius: 6px 18px 18px 18px;
  }

  .gl-composer-dock {
    padding: 16px 12px calc(var(--mobile-dock-h) + var(--safe-bottom) + 14px);
    background: linear-gradient(to top, var(--bg) 68%, color-mix(in srgb, var(--bg) 84%, transparent) 86%, transparent 100%);
    z-index: 30;
  }
}
</style>
