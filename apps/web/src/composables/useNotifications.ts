import { computed, ref } from 'vue'
import { getStoredToken } from '@/api/auth'
import request from '@/api/request'
import { completeTodo, getTodos } from '@/api/simplifiedWorkflow'
import { preferenceKey } from '@/utils/coreExperience'
import type { TaskItem } from '@/types/models'

export interface NotificationItem {
  id: string
  source: 'todo' | 'mcp_proposal'
  taskKey?: string
  taskType: string
  title: string
  description: string
  count: number
  priority: number
  actionPath: string
  createdAt?: string | null
  signature: string
  dismissible: boolean
}

interface RawWriteProposal {
  proposal_ref: string
  state: string
  expires_at?: string
  preview?: {
    version?: number
    library_preview?: { operation?: string }
    entries?: Array<{ operation?: { date?: string } }>
    operation?: { date?: string }
    after?: { planned_content?: string }
  }
}

const NOTIF_STORAGE_SUFFIX = 'notifications-read-v1'
const items = ref<NotificationItem[]>([])
const loading = ref(false)
const loadedOnce = ref(false)
const error = ref('')
const readMap = ref<Record<string, string>>({})
let loadedForToken: string | null = null
let inflight: Promise<void> | null = null
let listenersAttached = false

function storageKey(token?: string | null): string | null {
  return preferenceKey(token ?? getStoredToken(), NOTIF_STORAGE_SUFFIX)
}

function loadReadMap(): void {
  const key = storageKey()
  if (!key || typeof window === 'undefined' || !window.localStorage) {
    readMap.value = {}
    return
  }
  try {
    const raw = window.localStorage.getItem(key)
    const parsed = raw ? (JSON.parse(raw) as Record<string, string>) : {}
    readMap.value = parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    readMap.value = {}
  }
}

function saveReadMap(): void {
  const key = storageKey()
  if (!key || typeof window === 'undefined' || !window.localStorage) return
  try {
    window.localStorage.setItem(key, JSON.stringify(readMap.value))
  } catch {
    /* ignore storage quota / privacy mode failures */
  }
}

function mapTodo(task: TaskItem): NotificationItem {
  const id = `todo:${task.task_key}`
  const count = Number(task.count || 1)
  const description = task.description || ''
  const createdAt = task.created_at || ''
  return {
    id,
    source: 'todo',
    taskKey: task.task_key,
    taskType: task.task_type,
    title: task.title,
    description,
    count,
    priority: task.priority,
    actionPath: task.action_path || '/todos',
    createdAt: task.created_at ?? null,
    signature: `${id}|${count}|${description}|${createdAt}`,
    dismissible: true,
  }
}

function mapProposals(rows: RawWriteProposal[]): NotificationItem[] {
  const pending = rows.filter((p) => p.state === 'PENDING')
  if (!pending.length) return []
  const count = pending.length
  const first = pending[0]
  const id = 'mcp_proposal:pending'
  const summary =
    count === 1
      ? first.preview?.after?.planned_content ||
        (first.preview?.version === 4 ? '有一份训练计划组合提案等待你确认。' : '有一份外部课表提案等待你确认。')
      : `有 ${count} 份外部课表提案等待你确认。`
  const refs = pending
    .map((p) => p.proposal_ref)
    .sort()
    .join(',')
  return [
    {
      id,
      source: 'mcp_proposal',
      taskType: 'mcp_proposal_pending',
      title: '待确认课表提案',
      description: summary,
      count,
      priority: 35,
      actionPath: '/todos?section=proposals',
      createdAt: first.expires_at ?? null,
      signature: `${id}|${count}|${refs}`,
      dismissible: false,
    },
  ]
}

function attachGlobalListeners(): void {
  if (listenersAttached || typeof window === 'undefined') return
  listenersAttached = true
  const onRefresh = () => {
    void refresh(true)
  }
  window.addEventListener('garmin-facts-updated', onRefresh)
  window.addEventListener('gl-notifications-refresh', onRefresh)
}

async function refresh(force = false): Promise<void> {
  attachGlobalListeners()
  const token = getStoredToken()
  if (!token) {
    clearLocalState()
    return
  }
  if (loadedForToken !== token) {
    loadedForToken = token
    loadedOnce.value = false
    items.value = []
    error.value = ''
    loadReadMap()
  }
  if (inflight && !force) return inflight

  loading.value = true
  error.value = ''
  const run = (async () => {
    try {
      const [todoResp, proposalResp] = await Promise.allSettled([
        getTodos(30, true),
        request.get<RawWriteProposal[]>('/training-plan-write/proposals', { skipErrorMessage: true }),
      ])
      if (getStoredToken() !== token) return

      if (todoResp.status === 'rejected') {
        error.value = '通知与待办加载失败，请稍后重试。'
        return
      }

      const todoItems = (todoResp.value.items || []).map(mapTodo)
      const proposalItems =
        proposalResp.status === 'fulfilled' && Array.isArray(proposalResp.value)
          ? mapProposals(proposalResp.value)
          : []

      items.value = [...todoItems, ...proposalItems].sort((a, b) => a.priority - b.priority)
      loadedOnce.value = true
    } catch {
      if (getStoredToken() === token) {
        error.value = '通知与待办加载失败，请稍后重试。'
      }
    } finally {
      if (getStoredToken() === token) {
        loading.value = false
      }
      inflight = null
    }
  })()

  inflight = run
  return run
}

function isUnread(item: NotificationItem): boolean {
  return readMap.value[item.id] !== item.signature
}

function markRead(id: string): void {
  const target = items.value.find((item) => item.id === id)
  if (!target) return
  readMap.value = { ...readMap.value, [target.id]: target.signature }
  saveReadMap()
}

function markAllRead(): void {
  if (!items.value.length) return
  const next: Record<string, string> = { ...readMap.value }
  for (const item of items.value) {
    next[item.id] = item.signature
  }
  readMap.value = next
  saveReadMap()
}

async function dismissTodo(taskKey: string): Promise<void> {
  const token = getStoredToken()
  if (!token) return
  const response = await completeTodo(taskKey)
  if (getStoredToken() !== token) return
  const proposalItems = items.value.filter((i) => i.source === 'mcp_proposal')
  items.value = [...(response.items || []).map(mapTodo), ...proposalItems].sort((a, b) => a.priority - b.priority)
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('gl-notifications-refresh'))
  }
}

function clearLocalState(): void {
  items.value = []
  error.value = ''
  loading.value = false
  loadedOnce.value = false
  loadedForToken = null
  readMap.value = {}
}

export function notifyStateChanged(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('gl-notifications-refresh'))
  }
}

const pendingCount = computed(() => items.value.length)
const unreadCount = computed(() => items.value.filter((item) => isUnread(item)).length)
const hasIndicator = computed(() => unreadCount.value > 0 || pendingCount.value > 0)

export function useNotifications() {
  return {
    items,
    loading,
    loadedOnce,
    error,
    pendingCount,
    unreadCount,
    hasIndicator,
    isUnread,
    refresh,
    markRead,
    markAllRead,
    dismissTodo,
    clearLocalState,
  }
}
