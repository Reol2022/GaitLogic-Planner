<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/coach/index" />
  <!-- #endif -->
  <view :class="themeClass" class="chat-shell" @touchstart="navSwipe.start" @touchmove="navSwipe.move" @touchend="navSwipe.end" @touchcancel="navSwipe.cancel"><view class="coach-page-head"><PageHeader title="洛教练"><view class="chat-head"><view class="coach-identity"><image class="coach-head-icon" src="/static/tools/spark.png" /><view><text class="chat-name">洛教练</text></view></view><button class="head-button chat-toggle" @click="drawer = !drawer">{{ drawer ? '关闭' : '会话' }}</button></view></PageHeader></view>
    <view :class="['thread-pane', { 'thread-open':drawer }]">
      <button class="primary" :disabled="sending || loading || !!pendingTurn" @click="drawer=false;create()">＋ 新对话</button>
      <view class="row thread-search">
        <input class="input" v-model="query" :maxlength="80" placeholder="搜索当前对话" @confirm="search" />
        <button class="head-button" :disabled="loading || sending || query.trim().length<2" @click="search">查找</button>
      </view>
      <scroll-view scroll-y class="threads">
        <view v-if="hits">
          <button class="quiet-action" @click="resetSearch">返回会话列表</button>
          <text v-if="hits.length===0" class="muted">没有找到相关消息</text>
          <button v-for="hit in hits" :key="hit.id" class="thread" @click="around(hit.id)">{{ hit.content }}</button>
        </view>
        <view v-else>
        <button v-for="thread in conversations" :key="thread.id" :class="['thread',{chosen:thread.id===selected}]"
          :disabled="sending || loading || !!pendingTurn" @click="drawer=false; select(thread.id)">{{ thread.title || '未命名会话' }}</button>
        </view>
      </scroll-view>
      <button class="quiet-action" @click="platform.navigate('/pages/workspace/automation')">跑后复盘与课表授权</button>
      <button class="secondary" @click="platform.navigate('/pages/workspace/conversations')">管理会话</button>
    </view>
    <!-- #ifdef H5 -->
    <CoachFacts v-if="contextVisible && ownerReady" />
    <!-- #endif -->
    <scroll-view scroll-y class="chat-feed" :scroll-into-view="scrollTarget"><view class="feed-pad"><StatePanel :loading="loading" :error="error" @retry="load" />
    <view v-if="!loading && !error && history.length === 0" class="coach-welcome"><image class="coach-symbol" src="/static/navigation/coach-active.png" /><text class="welcome-title">今天想聊什么？</text><text class="body">{{ selected ? '选一个问题，或写下你关心的事。' : '新建对话，聊聊你的训练。' }}</text>
      <view v-if="selected && !pendingTurn && !sending"><button v-for="question in starters" :key="question.label" class="starter" @click="draft = question.text">{{ question.label }}</button></view>
    </view>
    <view v-for="card in postRuns" :key="card.record_ref" class="card">
      <text class="label">跑后小结 · {{ card.date }}</text>
      <text class="body">{{ card.distance_km }} 公里</text>
      <text class="muted">{{ card.assessment }}</text>
      <button v-if="selected" :disabled="sending || pendingTurn.length > 0" class="secondary" @click="draft = '帮我分析这次实际训练 ' + card.record_ref">深入复盘</button>
    </view>
    <button v-if="inContext" class="secondary" @click="load">返回最新对话</button>
    <button v-if="!inContext && history.length < total" :disabled="loading || sending" class="more-messages" @click="more">查看更早的消息</button>
    <view v-for="message in history" :key="message.id" :id="'msg-'+message.id" :class="message.role === 'user' ? 'card user-message' : 'card coach-message'">
      <view class="row"><text class="label">{{ message.role === 'user' ? '你' : message.role === 'assistant' ? '洛教练' : '系统' }}</text><text v-if="message.status !== 'completed'" class="muted">{{ messageStatus(message.status) }}</text></view>
      <MarkdownMessage v-if="(message.content ?? '').trim().length > 0" class="coach-md-host" :content="message.content ?? ''" :annotations="visibleTerms(message.presentation)" />
      <text v-else class="muted">{{ emptyMessageText(message.status) }}</text>
      <CoachStructuredResponse v-if="message.role === 'assistant' && message.status === 'completed'" :presentation="message.presentation" :disabled="sending || loading || pendingTurn.length > 0" @question="sendSuggested(message.id,$event)" @proposal="platform.navigate('/pages/workspace/weekly?proposal_id='+$event)" />
      <button v-if="message.role === 'assistant' && message.status === 'completed' && message.plan_job_id" class="secondary" @click="platform.navigate('/pages/workspace/ai-plan?job_id=' + message.plan_job_id)">查看训练计划草稿与进度</button>
      <text v-for="(warning, index) in message.warnings" :key="'w' + index" class="coach-warning">{{ warning.message }}</text>
      <button v-if="(message.limitations?.length ?? 0) > 0" class="copy-action" :aria-expanded="openLimitId === message.id" @click="openLimitId = openLimitId === message.id ? '' : message.id">{{ openLimitId === message.id ? '收起数据说明' : '查看数据说明' }}</button>
      <view v-if="openLimitId === message.id"><text v-for="(limit, index) in message.limitations" :key="'l' + index" class="muted spaced">{{ limitationLabel(limit.message) }}</text></view>
      <button v-if="message.role === 'assistant' && message.content != null && message.content.trim().length > 0" class="copy-action" @click="platform.copy(message.content)">复制回答</button>
      <button v-if="message.role!=='system'" class="copy-action" :disabled="sending || loading || !!pendingTurn" @click="erase(message.id)">删除消息</button>
    </view>
    <text v-if="sending && preview" class="body">{{ preview }}</text>
    <view v-if="sending && progress != null && !progress.terminal" class="progress-card"><view class="progress-head"><view class="progress-dot" /><text class="progress-title">{{ stageLabel(progress.stage) }}</text></view><text v-if="progress.summary.length === 0" class="muted">请稍候</text><text v-else class="muted">{{ progress.summary[progress.summary.length - 1].message }}</text></view>
    <view v-if="pendingTurn.length > 0 && !sending" class="notice"><text class="notice-text">{{ sending ? '正在等待服务端回答。' : '本轮结果尚待核对，请勿重复发送。' }}离开页面或取消等待，不代表服务端停止。</text><button :disabled="loading || sending" class="secondary" @click="checkPending">核对本轮状态与消息</button></view>
    <view id="conversation-latest" class="latest-anchor" />
  </view></scroll-view>
    <view v-if="selected.length > 0" class="composer" :style="composerStyle">
      <view class="send-row"><textarea v-model="draft" class="input chat-input" auto-height :adjust-position="false" :always-embed="true" :cursor-spacing="18" placeholder="询问训练记录、计划或复盘" :maxlength="4000" :disabled="sending || pendingTurn.length > 0" @touchstart.stop="navSwipe.cancel" @focus="onComposerFocus" @blur="keyboard.onBlur" @keyboardheightchange="onComposerKeyboard" />
      <button :class="loading || sending || pendingTurn.length > 0 || draft.trim().length === 0 ? 'primary send-button send-button-disabled' : 'primary send-button'" :disabled="loading || sending || pendingTurn.length > 0 || draft.trim().length === 0" @click="send">{{ sending ? '等待中' : '发送' }}</button></view>
      <view v-if="pendingTurn" class="row">
        <button class="secondary" :disabled="cancelling || loading" @click="cancelTurn">{{ cancelling ? '正在取消' : '取消生成' }}</button>
        <button v-if="sending" class="quiet-action" @click="cancelWait">停止等待</button>
      </view>
    </view>
    <text class="chat-note">建议仅供训练参考，不替代医疗诊断；修改课表需确认。</text>
  </view>
</template>
<script setup lang="ts">
// #ifdef H5
import CoachFacts from '../../components/training/CoachFacts.vue'
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import PageHeader from '../../components/common/PageHeader.vue'
import { limitationLabel } from '../../utils/presentation'
import { useTheme } from '../../services/theme'
import { useKeyboardAvoidance, type KeyboardEventLike } from '../../services/keyboard'
import { ref, nextTick, computed } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import {takeIntent} from '../../services/destinations'
import { api, auth, requireAuth, platform } from '../../services/runtime'
import { tabSwipe } from '../../utils/swipe'
import { ChatService } from '../../services/chat/service'
import { ApiError } from '../../services/api/client'
import type { Conversation, Message, Progress } from '../../types/contracts'
import { turnId } from '../../utils/id'
import { emptyMessageText, messageStatus } from '../../utils/display'
import CoachStructuredResponse from "../../components/coach/CoachStructuredResponse.vue"
import { visibleTerms, type SuggestedQuestion, type FollowUpRef } from "../../utils/coachPresentation"
import MarkdownMessage from '../../components/coach/MarkdownMessage.vue'
import StatePanel from '../../components/common/StatePanel.vue'
function stageLabel(stage: string): string {
  const labels: Record<string,string> = { QUEUED: '正在排队', CONTEXT_LOADING: '正在读取对话', FACTS_LOADING: '正在读取训练记录', FACTS_READY: '训练记录已返回', GENERATING: '正在组织回答', VALIDATING: '正在核对回答', COMPLETED: '回答已完成', FAILED: '本次未完成' }
  return labels[stage] || '正在查询进度'
}
const openLimitId = ref('')
const starters = [
  { label: '解读今日训练', text: '今天这次跑得怎么样？' }, { label: '查看近期变化', text: '帮我分析近期训练量和关键课' },
  { label: '讨论训练计划', text: '帮我解读接下来的训练安排' }, { label: '了解运动科学', text: '轻松跑和恢复跑有什么区别？' },
]
import { streamTurn } from '../../services/chat/stream'
import { openStream, supportsStreaming } from '../../adapters/transport/stream'
import { getApiBaseUrl } from '../../config/environment'
const drawer = ref(false)
const preview = ref('')
const cancelling = ref(false)
const service = new ChatService(api)
const scrollTarget = ref('')
const keyboard = useKeyboardAvoidance()
const composerStyle = computed(() => keyboard.state.height > 0 ? { paddingBottom: (keyboard.state.height + 6) + 'px' } : {})
async function scrollLatest(): Promise<void> { scrollTarget.value = ''; await nextTick(); scrollTarget.value = 'conversation-latest' }
function onComposerFocus(event?: KeyboardEventLike): void { keyboard.onFocus('conversation-latest', event); void scrollLatest() }
function onComposerKeyboard(event?: KeyboardEventLike): void { keyboard.onKeyboardHeightChange(event); if (keyboard.state.height > 0) void scrollLatest() }
const conversations = ref<Conversation[]>([]); const history = ref<Message[]>([]); const selected = ref(''); const draft = ref('')
type PostRunCard = { record_ref: string; date: string; distance_km: number; assessment: string }
const postRuns = ref<PostRunCard[]>([])
let cancelPostRuns: (() => void) | null = null
async function loadPostRuns(current: number): Promise<void> {
  const operation = api.get<PostRunCard[]>('/coach/post-run')
  cancelPostRuns = () => operation.cancel()
  try { const cards = await operation.promise; if (current === generation) postRuns.value = cards }
  catch { /* Optional, does not affect chat. */ }
  finally { if (current === generation) cancelPostRuns = null }
}
const loading = ref(false); const sending = ref(false); const error = ref(''); const total = ref(0); const progress = ref<Progress | null>(null)
const pendingTurn = ref(''); let pendingConversation = ''; let owner: number | null = null; let page = 1; let generation = 0; let sendCancel: (() => void) | null = null; let createCancel: (() => void) | null = null
function describe(cause: unknown): string { return cause instanceof ApiError ? cause.message : '对话读取失败，请检查网络或登录状态后重试。' }
function stop(): void { generation++; preview.value = ''; cancelling.value = false; sendCancel?.(); sendCancel = null; createCancel?.(); createCancel = null; cancelPostRuns?.(); cancelPostRuns = null; service.cancelReads(); loading.value = false; sending.value = false }
function hide(): void { resetSearch(); drawer.value=false; keyboard.reset(); if (pendingTurn.value.length > 0) error.value = '已离开本页等待；服务端可能仍在处理，返回后请核对本轮状态。'; stop(); conversations.value = []; history.value = []; progress.value = null }
function resetOwner(): void { openLimitId.value = ''; selected.value = ''; pendingTurn.value = ''; pendingConversation = ''; draft.value = ''; history.value = []; postRuns.value = []; total.value = 0; progress.value = null }
async function readMessages(id: string, current: number, requestedPage: number = 1): Promise<void> {
  const result = await service.messages(id, requestedPage)
  if (current !== generation) return
  const merged = requestedPage === 1 ? result.items : history.value.concat(result.items.filter((item: Message) => !history.value.some((stored: Message) => stored.id === item.id)))
  history.value = merged.sort((a: Message, b: Message) => a.sequence_no - b.sequence_no); total.value = result.total; page = requestedPage
  if (requestedPage === 1) await scrollLatest()
}
const query=ref('')
const hits=ref<Message[] | null>(null)
const inContext=ref(false)
function resetSearch(){ hits.value=null;query.value='';inContext.value=false }
function conversationPath(){ return '/coach/conversations/'+encodeURIComponent(selected.value) }
async function search(){
  if(loading.value || sending.value || !selected.value || query.value.trim().length<2)return
  const current=generation
  loading.value=true
  try{
    const result=await api.post<{items:Message[]}>(conversationPath()+'/history-search',{keyword:query.value.trim()}).promise
    if(current===generation)hits.value=result.items
  }catch(cause){if(current===generation){error.value=describe(cause);drawer.value=false}}
  finally{if(current===generation)loading.value=false}
}
async function around(id:string){
  if(loading.value||sending.value)return
  const current=generation
  loading.value=true
  try{
    const result=await api.get<{items:Message[]}>(conversationPath()+'/messages/'+encodeURIComponent(id)+'/around').promise
    if(current!==generation)return
    history.value=result.items.slice().sort((a,b)=>a.sequence_no-b.sequence_no)
    inContext.value=true; drawer.value=false; scrollTarget.value=''
    await nextTick()
    if(current===generation)scrollTarget.value='msg-'+id
  }catch(cause){if(current===generation){error.value=describe(cause);drawer.value=false}}
  finally{if(current===generation)loading.value=false}
}
async function erase(id:string){
  if(sending.value||loading.value||pendingTurn.value)return
  const current=generation, conversation=selected.value
  const answer=await uni.showModal({title:'删除这条消息？',content:'将同时移除本轮问答和相关历史引用，删除后无法恢复。',confirmText:'删除',confirmColor:'#b42318'})
  if(!answer.confirm||current!==generation||selected.value!==conversation||sending.value||loading.value||pendingTurn.value)return
  loading.value=true
  try{
    await api.delete(conversationPath()+'/messages/'+encodeURIComponent(id)).promise
    if(current===generation)await load()
  }catch(cause){if(current===generation)error.value=describe(cause)}
  finally{if(current===generation)loading.value=false}
}
async function load(): Promise<void> {
  resetSearch()
  stop(); const current = generation; loading.value = true
  try {
    if (!await requireAuth()) { if (current === generation) { resetOwner(); error.value = '请登录后查看对话。' }; return }
    if (current !== generation) return
    if (owner !== auth.state.user?.id) { resetOwner(); owner = auth.state.user?.id ?? null }
    ownerReady.value=true
    const intent=takeIntent('coach')
    if(intent && !draft.value && !pendingTurn.value)draft.value=intent.prompt
    postRuns.value = []; void loadPostRuns(current)
    const result = await service.listConversations()
    if (current !== generation) return
    conversations.value = result.items
    if (pendingTurn.value.length > 0) selected.value = pendingConversation
    else if (selected.value.length === 0 || !result.items.some((item: Conversation) => item.id === selected.value)) {
      const primary=result.items.find(item=>item.is_default) || await service.defaultConversation()
      if(current!==generation)return
      selected.value=primary.id
      if(!conversations.value.some(item=>item.id===primary.id))conversations.value=[primary,...conversations.value]
    }
    if (selected.value.length > 0 && !pendingTurn.value) {
      try { const timeline=await service.timeline(selected.value); if(current!==generation)return
        if(timeline.active_turn_id){pendingTurn.value=timeline.active_turn_id;pendingConversation=selected.value}
      } catch { /* Old endpoint compatibility; the normal history remains readable. */ }
    }
    if (selected.value.length > 0) await readMessages(selected.value, current)
    if (current === generation) error.value = pendingTurn.value.length > 0 ? '本轮结果尚未确认，请使用状态核对，不要重复发送。' : ''
  } catch (cause: unknown) { if (current === generation) error.value = describe(cause) }
  finally { if (current === generation) loading.value = false }
}
async function create(): Promise<void> {
  if (loading.value || sending.value || pendingTurn.value.length > 0) return
  const current = generation; loading.value = true
  try {
    // createConversation exposes only a Promise; retain a page-owned operation
    // for this POST so hiding this page never aborts another page's requests.
    const operation = api.post<Conversation>('/coach/conversations', {}); createCancel = () => operation.cancel(); const item = await operation.promise
    if (current !== generation) return
    resetSearch(); draft.value = ''; conversations.value = [item].concat(conversations.value); selected.value = item.id; history.value = []; total.value = 0; page = 1; error.value = ''
  } catch (cause: unknown) { if (current === generation) error.value = describe(cause) }
  finally { if (current === generation) { loading.value = false; createCancel = null } }
}
async function select(id: string): Promise<void> {
  if (loading.value || sending.value || pendingTurn.value.length > 0) return
  resetSearch(); if (selected.value !== id) draft.value = ''; const current = generation; loading.value = true; selected.value = id; history.value = []; total.value = 0
  try {
    const timeline = await service.timeline(id)
    if (current !== generation) return
    if (timeline.active_turn_id) { pendingTurn.value = timeline.active_turn_id; pendingConversation = id }
    await readMessages(id, current)
    if (current === generation) error.value = ''
  }
  catch (cause: unknown) { if (current === generation) error.value = describe(cause) }
  finally { if (current === generation) loading.value = false }
}
async function more(): Promise<void> {
  if (loading.value || sending.value) return
  const current = generation; loading.value = true
  try { await readMessages(selected.value, current, page + 1); if (current === generation) error.value = '' }
  catch (cause: unknown) { if (current === generation) error.value = describe(cause) }
  finally { if (current === generation) loading.value = false }
}
async function sendSuggested(messageId: string, question: SuggestedQuestion): Promise<void> {
  if (loading.value || sending.value || pendingTurn.value.length > 0) return
  loading.value=true
  try {
    const run=generation
    const primary=await service.defaultConversation()
    if(run!==generation)return
    selected.value=primary.id
    if (!conversations.value.some(c=>c.id===primary.id)) conversations.value=[primary,...conversations.value]
    await readMessages(primary.id,run)
    if(run!==generation)return
    draft.value=question.question
  } catch (cause:unknown) { error.value=describe(cause); return }
  finally { loading.value=false }
  await sendWithOrigin({message_id:messageId,question_id:question.id})
}
async function send(): Promise<void> { await sendWithOrigin() }
async function sendWithOrigin(followUp?: FollowUpRef): Promise<void> {
  if (loading.value || sending.value || pendingTurn.value.length > 0 || selected.value.length === 0 || draft.value.trim().length === 0) return
  resetSearch(); const current = generation; const text = draft.value.trim(); pendingTurn.value = turnId(); pendingConversation = selected.value; sending.value = true; progress.value = null
  try {
    const reportProgress = (value: Progress) => {
      if (current === generation && sending.value && pendingTurn.value) progress.value = value.terminal ? null : value
    }
    // Choose the transport before posting. Never replay a turn after a broken stream.
    const operation = supportsStreaming()
      ? streamTurn(openStream, {
          token: () => auth.state.token, epoch: () => auth.epoch(),
          invalidate: () => { auth.invalidate(); platform.relaunch('/pages/auth/login') }
        }, getApiBaseUrl(), selected.value, text, pendingTurn.value, reportProgress,
        answer => { if (current === generation) preview.value = answer }, followUp)
      : service.send(selected.value, text, pendingTurn.value, reportProgress, followUp)
    sendCancel = () => operation.cancel(); const result = await operation.promise
    if (current !== generation) return
    progress.value = null
    preview.value = ''
    const local: Message = { id: result.message_id, role: 'assistant', content: result.content, status: result.status, sequence_no: (history.value[history.value.length - 1]?.sequence_no ?? 0) + 2, presentation: result.response?.presentation ?? null, plan_job_id: result.response?.plan_job_id, warnings: result.response?.warnings ?? [], limitations: result.response?.limitations ?? [] }
    history.value = history.value.filter((item: Message) => item.id !== local.id).concat([local]); error.value = ''
    if (['completed', 'failed', 'cancelled'].includes(result.status.toLowerCase())) {
      pendingTurn.value = ''
      if (result.status.toLowerCase() === 'completed') draft.value = ''
    }
    else error.value = '服务端尚未返回明确终态，请核对本轮状态。'
    await readMessages(selected.value, current)
  } catch (cause: unknown) { if (current === generation) error.value = describe(cause) + (pendingTurn.value.length > 0 ? ' 本轮是否已完成尚不确定，请核对状态，不会自动重发。' : ' 回答已收到，但历史刷新失败，可重新读取。') }
  finally { if (current === generation) { sending.value = false; progress.value = null; sendCancel = null } }
}
async function cancelTurn() {
  if (!pendingTurn.value || cancelling.value) return
  const current = generation, turn = pendingTurn.value
  cancelling.value = true
  try {
    await service.cancelTurn(pendingConversation, turn)
    if (current !== generation || pendingTurn.value !== turn) return
    stop()
    await checkPending()
  } catch {
    if (current === generation && pendingTurn.value === turn) error.value = '暂时无法确认服务端是否已取消，请核对本轮状态。'
  } finally { if (current === generation) cancelling.value = false }
}
function cancelWait(): void { stop(); progress.value = null; error.value = '已取消本页网络等待与轮询，不代表服务端停止。请核对本轮状态。' }
async function checkPending(): Promise<void> {
  if (pendingTurn.value.length === 0 || loading.value || sending.value) return
  const current = generation; loading.value = true
  try {
    const result = await service.turnStatus(pendingConversation, pendingTurn.value)
    if (current !== generation) return
    progress.value = null
    await readMessages(pendingConversation, current)
    if (current !== generation) return
    if (result.progress.terminal) {
      pendingTurn.value = ''
      if (result.message_status.toLowerCase() === 'completed') draft.value = ''
      error.value = ''
    }
    else error.value = '服务端尚未返回终态。稍后可再次核对；不要重复发送。'
  } catch (cause: unknown) { if (current === generation) error.value = describe(cause) + ' 未确认本轮终态，保留请求标识以供后续核对。' }
  finally { if (current === generation) loading.value = false }
}
const ownerReady=ref(false)
const contextVisible=ref(false)
// #ifdef H5
function sizeContext(){contextVisible.value=window.innerWidth>=1280}
// #endif
function leaveCoach(){
  ownerReady.value=false
  // #ifdef H5
  window.removeEventListener('resize',sizeContext)
  // #endif
  hide()
}
onShow(() => {
  // #ifdef H5
  sizeContext()
  window.addEventListener('resize',sizeContext)
  // #endif
  void load()
})
onHide(leaveCoach);onUnload(leaveCoach)
const navSwipe = tabSwipe('/pages/coach/index', path => platform.tab(path))
const themeClass = useTheme(true)
</script>

<style scoped>
.thread-search {margin-top:12px}
.thread-search .input {flex:1; min-width:0; height:40px;font-size:13px}

/* #ifdef MP-WEIXIN || H5 */
.progress-dot { animation: pulse 1.2s ease-in-out infinite alternate; }
.coach-message { animation: reveal 0.2s ease-out; }
@keyframes pulse { from { opacity: 0.35; } to { opacity: 1; } }
@keyframes reveal { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }
/* #endif */
.coach-welcome { padding: 24px 6px; margin-top: 8px; }
.coach-symbol { display:block; width: 46px; height: 46px; margin-bottom: 16px; }
.welcome-title { display:block; font-size: 24px; font-weight: 700; color: var(--tone-text); margin-bottom: 8px; }
.starter { align-self: stretch; margin: 8px 0 0; padding: 0 16px; border: 1px solid; border-color: var(--tone-line); background-color: var(--tone-surface); border-radius: 12px; font-size: 14px; font-weight: 500; color: var(--tone-text); line-height: 44px; text-align: left; }
.copy-action { align-self: flex-start; background-color: transparent; color: var(--tone-muted); margin: 6px 0 0; padding: 0; font-size: 12px; line-height: 34px; border: 0; }
.latest-anchor { height: 1px; width: 100%; }
.conversation-scroll { height: 44px; margin-top: 4px; }
.conversation-row { display: flex; flex-direction: row; padding: 0 16px; }
.conversation-button { flex-shrink: 0; margin: 0 8px 0 0; padding: 0 12px; border-radius: 999px; border: 1px solid; border-color: var(--tone-line); background-color: var(--tone-surface); color: var(--tone-muted); font-size: 12px; line-height: 32px; }
.user-message { background-color: var(--tone-blue-soft); border-color: var(--tone-blue-soft); margin-left: 36px; border-radius: 16px 4px 16px 16px; padding: 12px 14px; }
.coach-message { background-color: var(--tone-surface); border: 1px solid; border-color: var(--tone-line); border-radius: 4px 16px 16px 16px; padding: 14px 15px; margin-right: 0; }
.chat-shell { display: flex; flex-direction: column; height: 100%; background-color: var(--tone-canvas); }
.progress-card { margin: 10px 0; padding: 13px 15px; border: 1px solid; border-color: var(--tone-primary); border-radius: 12px; background-color: var(--tone-primary-soft); }
.progress-head { display: flex; flex-direction: row; align-items: center; margin-bottom: 5px; }
.progress-dot { width: 8px; height: 8px; border-radius: 4px; margin-right: 8px; background-color: var(--tone-primary); }
.progress-title { color: var(--tone-primary-ink); font-size: 14px; font-weight: 700; }
.coach-identity { display: flex; flex-direction: row; align-items: center; }
.coach-head-icon { width: 24px; height: 24px; margin-right: 8px; }
.coach-page-head { padding: 0 16px; }
.chat-head { display: flex; flex-direction: row; align-items: center; justify-content: space-between; min-height: 32px; }
.conversation-current { background-color: var(--tone-blue-soft); border-color: var(--tone-brand); color: var(--tone-brand); font-weight: 600; }
.coach-caption { color: var(--tone-muted); font-size: 11px; margin-top: 2px; }
.more-messages { background-color: transparent; color: var(--tone-brand); font-size: 12px; font-weight: 600; margin: 0 0 10px; line-height: 34px; border: 0; }
.chat-name { font-size: 17px; font-weight: 700; color: var(--tone-text); }
.head-actions,.send-row { display: flex; flex-direction: row; align-items: center; }
.head-button { margin: 0 0 0 8px; border: 0; padding: 0 6px; font-size: 12px; font-weight: 600; line-height: 32px; color: var(--tone-brand); background-color: transparent; }
.coach-warning { color: var(--tone-warning); background-color: var(--tone-warning-bg); border-left: 3px solid; border-left-color: var(--tone-warning-line); padding: 8px 10px; border-radius: 6px; margin: 8px 0 4px; font-size: 13px; line-height: 20px; }
.chat-feed { flex: 1; min-height: 0; }
.feed-pad { padding: 14px 16px; }
.composer { padding: 10px 14px 6px; background-color: var(--tone-surface); border-top: 1px solid; border-top-color: var(--tone-line); }
.chat-input { flex: 1; min-width: 0; min-height: 42px; max-height: 104px; padding-top: 8px; padding-bottom: 8px; }
.send-button { margin: 0 0 0 8px; padding: 0 16px; line-height: 42px; }
.send-button-disabled { background-color: var(--tone-control); color: var(--tone-muted); }
/* #ifdef MP-WEIXIN */
button[disabled].send-button-disabled { background-color: var(--tone-control); color: var(--tone-muted); }
/* #endif */
.chat-note { background-color: var(--tone-surface); text-align: center; padding: 4px 10px 8px; padding-bottom: calc(8px + env(safe-area-inset-bottom)); color: var(--tone-muted); font-size: 11px; }
</style>
