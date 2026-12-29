<template>
  <div ref="anchorRef" class="gl-notif-anchor">
    <button
      ref="triggerRef"
      type="button"
      class="gl-icon-btn gl-bell-btn"
      :class="{ 'is-open': open }"
      :aria-label="buttonAriaLabel"
      :aria-expanded="open"
      aria-haspopup="dialog"
      @click="togglePanel"
    >
      <AppIcon name="bell" :size="17" />
      <span v-if="hasIndicator" class="gl-bell-dot gl-badge-pop" aria-hidden="true" />
    </button>

    <!-- Desktop Floating Glass Popover -->
    <Teleport v-if="isDesktop" to="body">
      <Transition name="gl-popover">
        <div
          v-if="open"
          ref="popoverRef"
          class="gl-notif-popover gl-glass"
          :class="`gl-glass--${preference.glassTier}`"
          :style="popoverStyle"
          role="dialog"
          aria-label="通知与待办中心"
        >
          <div class="gl-notif-head">
            <div class="gl-notif-head__copy">
              <strong>通知与待办</strong>
              <small>{{ summaryText }}</small>
            </div>
            <div class="gl-notif-head__actions">
              <button
                type="button"
                class="gl-notif-mark-all"
                :disabled="unreadCount === 0 || loading"
                @click="markAllRead"
              >
                全部已读
              </button>
              <button
                type="button"
                class="gl-notif-icon-mini"
                :disabled="loading"
                aria-label="刷新通知"
                @click="() => refresh(true)"
              >
                <AppIcon name="refresh" :size="14" :class="{ 'gl-spin': loading }" />
              </button>
            </div>
          </div>

          <div v-if="items.length > 0" class="gl-notif-tabs">
            <SegmentedControl v-model="filterTab" :options="tabOptions" full />
          </div>

          <div class="gl-notif-body">
            <div v-if="loading && !loadedOnce" class="gl-notif-skeletons" aria-busy="true" aria-label="正在加载通知">
              <div v-for="n in 3" :key="n" class="gl-notif-skel-row">
                <span class="gl-skeleton gl-notif-skel-icon" />
                <div class="gl-notif-skel-lines">
                  <span class="gl-skeleton" style="height: 13px; width: 58%" />
                  <span class="gl-skeleton" style="height: 11px; width: 86%" />
                </div>
              </div>
            </div>

            <div v-else-if="error" class="gl-notif-state" role="alert">
              <AppIcon name="alert" :size="20" color="var(--err)" />
              <p>{{ error }}</p>
              <button type="button" class="gl-btn-secondary gl-btn-sm" @click="() => refresh(true)">重试</button>
            </div>

            <div v-else-if="filteredItems.length === 0" class="gl-notif-state">
              <span class="gl-notif-empty-icon">
                <AppIcon name="check" :size="22" color="var(--ok)" />
              </span>
              <p>{{ filterTab === 'unread' ? '没有未读消息，未处理事项仍保留在“全部”中。' : '当前没有未读通知或待处理事项' }}</p>
            </div>

            <TransitionGroup v-else name="gl-list-item" tag="ul" class="gl-notif-list">
              <li
                v-for="item in filteredItems"
                :key="item.id"
                class="gl-notif-item"
                :class="{ 'is-unread': isUnread(item) }"
              >
                <button type="button" class="gl-notif-item__main" @click="handleOpenItem(item)">
                  <span class="gl-notif-item__icon" :class="toneClass(item.taskType)">
                    <AppIcon :name="iconNameFor(item.taskType)" :size="16" />
                  </span>
                  <span class="gl-notif-item__copy">
                    <span class="gl-notif-item__title-row">
                      <strong>{{ item.title }}</strong>
                      <span v-if="item.count > 1" class="gl-badge gl-notif-count">{{ item.count }} 项</span>
                      <span v-if="isUnread(item)" class="gl-notif-unread-dot" aria-label="未读" />
                    </span>
                    <small v-if="item.description">{{ item.description }}</small>
                  </span>
                  <AppIcon name="right" :size="14" color="var(--dim)" class="gl-notif-arrow" />
                </button>
                <button
                  v-if="item.dismissible && item.taskKey"
                  type="button"
                  class="gl-notif-dismiss"
                  :disabled="busyKey === item.taskKey"
                  :aria-label="`忽略 ${item.title}`"
                  @click.stop="handleDismiss(item.taskKey)"
                >
                  忽略
                </button>
              </li>
            </TransitionGroup>
          </div>

          <footer class="gl-notif-foot">
            <button type="button" class="gl-notif-foot__btn" @click="goTaskCenter">
              <span>查看待办中心</span>
              <AppIcon name="right" :size="14" />
            </button>
          </footer>
        </div>
      </Transition>
    </Teleport>

    <!-- Mobile Bottom Sheet -->
    <BottomSheet v-else v-model="open" title="通知与待办">
      <div class="gl-notif-mobile">
        <div class="gl-notif-mobile-bar">
          <small>{{ summaryText }}</small>
          <div class="gl-notif-head__actions">
            <button
              type="button"
              class="gl-notif-mark-all"
              :disabled="unreadCount === 0 || loading"
              @click="markAllRead"
            >
              全部已读
            </button>
            <button
              type="button"
              class="gl-notif-icon-mini"
              :disabled="loading"
              aria-label="刷新通知"
              @click="() => refresh(true)"
            >
              <AppIcon name="refresh" :size="14" :class="{ 'gl-spin': loading }" />
            </button>
          </div>
        </div>

        <div v-if="items.length > 0" class="gl-notif-mobile-tabs">
          <SegmentedControl v-model="filterTab" :options="tabOptions" full />
        </div>

        <div v-if="loading && !loadedOnce" class="gl-notif-skeletons" aria-busy="true">
          <div v-for="n in 3" :key="n" class="gl-notif-skel-row">
            <span class="gl-skeleton gl-notif-skel-icon" />
            <div class="gl-notif-skel-lines">
              <span class="gl-skeleton" style="height: 13px; width: 58%" />
              <span class="gl-skeleton" style="height: 11px; width: 86%" />
            </div>
          </div>
        </div>

        <div v-else-if="error" class="gl-notif-state" role="alert">
          <AppIcon name="alert" :size="20" color="var(--err)" />
          <p>{{ error }}</p>
          <button type="button" class="gl-btn-secondary gl-btn-sm" @click="() => refresh(true)">重试</button>
        </div>

        <div v-else-if="filteredItems.length === 0" class="gl-notif-state">
          <span class="gl-notif-empty-icon">
            <AppIcon name="check" :size="22" color="var(--ok)" />
          </span>
          <p>{{ filterTab === 'unread' ? '没有未读消息，未处理事项仍保留在“全部”中。' : '当前没有未读通知或待处理事项' }}</p>
        </div>

        <ul v-else class="gl-notif-list">
          <li
            v-for="item in filteredItems"
            :key="item.id"
            class="gl-notif-item"
            :class="{ 'is-unread': isUnread(item) }"
          >
            <button type="button" class="gl-notif-item__main" @click="handleOpenItem(item)">
              <span class="gl-notif-item__icon" :class="toneClass(item.taskType)">
                <AppIcon :name="iconNameFor(item.taskType)" :size="16" />
              </span>
              <span class="gl-notif-item__copy">
                <span class="gl-notif-item__title-row">
                  <strong>{{ item.title }}</strong>
                  <span v-if="item.count > 1" class="gl-badge gl-notif-count">{{ item.count }} 项</span>
                  <span v-if="isUnread(item)" class="gl-notif-unread-dot" aria-label="未读" />
                </span>
                <small v-if="item.description">{{ item.description }}</small>
              </span>
              <AppIcon name="right" :size="14" color="var(--dim)" class="gl-notif-arrow" />
            </button>
            <button
              v-if="item.dismissible && item.taskKey"
              type="button"
              class="gl-notif-dismiss"
              :disabled="busyKey === item.taskKey"
              :aria-label="`忽略 ${item.title}`"
              @click.stop="handleDismiss(item.taskKey)"
            >
              忽略
            </button>
          </li>
        </ul>
      </div>

      <template #footer>
        <button type="button" class="gl-btn-primary gl-w-full" @click="goTaskCenter">
          查看待办中心
        </button>
      </template>
    </BottomSheet>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { AppIcon, BottomSheet, SegmentedControl, useBreakpoints, useTheme, type IconName } from '@/design-system'
import { useNotifications, type NotificationItem } from '@/composables/useNotifications'

const router = useRouter()
const { isDesktop } = useBreakpoints()
const { preference } = useTheme()
const {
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
} = useNotifications()

const open = ref(false)
const filterTab = ref<'all' | 'unread'>('all')
const busyKey = ref<string | null>(null)
const anchorRef = ref<HTMLElement | null>(null)
const triggerRef = ref<HTMLButtonElement | null>(null)
const popoverRef = ref<HTMLElement | null>(null)
const popoverPos = ref<{ top: number; right: number }>({ top: 60, right: 20 })

const buttonAriaLabel = computed(() => {
  if (!hasIndicator.value) return '通知中心（暂无待处理事项）'
  return `通知中心（待处理 ${pendingCount.value} 项，未读 ${unreadCount.value} 项）`
})

const summaryText = computed(() => {
  if (pendingCount.value === 0) return '暂无待处理事项'
  return `待处理 ${pendingCount.value} 项 · 未读 ${unreadCount.value} 项`
})

const tabOptions = computed(() => [
  { value: 'all', label: `全部 (${pendingCount.value})` },
  { value: 'unread', label: `未读 (${unreadCount.value})` },
])

const filteredItems = computed(() =>
  filterTab.value === 'unread' ? items.value.filter((item) => isUnread(item)) : items.value,
)

const popoverStyle = computed(() => ({
  top: `${popoverPos.value.top}px`,
  right: `${popoverPos.value.right}px`,
}))

function updatePopoverPosition() {
  if (!triggerRef.value || typeof window === 'undefined') return
  const rect = triggerRef.value.getBoundingClientRect()
  const right = Math.max(12, window.innerWidth - rect.right)
  const top = Math.max(12, rect.bottom + 10)
  popoverPos.value = { top, right }
}

function togglePanel() {
  open.value = !open.value
  if (open.value) {
    filterTab.value = 'all'
    if (isDesktop.value) updatePopoverPosition()
    void refresh(true)
  }
}

function iconNameFor(taskType: string): IconName {
  if (taskType === 'subjective_data_missing') return 'check'
  if (taskType === 'activity_needs_review' || taskType === 'sync_failed') return 'alert'
  if (taskType === 'provider_reauthentication_required') return 'link'
  if (taskType === 'weekly_review_ready' || taskType === 'cycle_ending_soon') return 'cal'
  if (taskType === 'mcp_proposal_pending') return 'spark'
  return 'bell'
}

function toneClass(taskType: string): string {
  if (taskType === 'activity_needs_review' || taskType === 'sync_failed' || taskType === 'provider_reauthentication_required') {
    return 'is-warn'
  }
  if (taskType === 'mcp_proposal_pending' || taskType === 'plan_adjustment_ready') {
    return 'is-accent'
  }
  return 'is-info'
}

function handleOpenItem(item: NotificationItem) {
  markRead(item.id)
  open.value = false
  void router.push(item.actionPath || '/todos')
}

async function handleDismiss(taskKey: string) {
  if (busyKey.value) return
  busyKey.value = taskKey
  try {
    await dismissTodo(taskKey)
    ElMessage.success('已从待办列表移除')
  } catch {
    ElMessage.error('暂时无法更新待办状态，请稍后重试')
  } finally {
    busyKey.value = null
  }
}

function goTaskCenter() {
  open.value = false
  void router.push('/todos')
}

function onPointerDownOutside(event: PointerEvent) {
  if (!open.value || !isDesktop.value) return
  const target = event.target as Node | null
  if (!target) return
  if (anchorRef.value?.contains(target) || popoverRef.value?.contains(target)) return
  open.value = false
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && open.value) open.value = false
}

function onResize() {
  if (open.value && isDesktop.value) updatePopoverPosition()
}

watch(open, (isOpen) => {
  if (isOpen && isDesktop.value) {
    void nextTick(updatePopoverPosition)
  }
})

onMounted(() => {
  window.addEventListener('pointerdown', onPointerDownOutside)
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', onResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('pointerdown', onPointerDownOutside)
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', onResize)
})
</script>

<style scoped>
.gl-notif-anchor {
  position: relative;
  display: inline-flex;
  align-items: center;
}

.gl-icon-btn {
  width: 34px;
  height: 34px;
  border-radius: 11px;
  border: 0;
  background: transparent;
  color: var(--mut);
  display: grid;
  place-items: center;
  cursor: pointer;
  position: relative;
  transition:
    background-color var(--dur-fast) ease,
    color var(--dur-fast) ease,
    transform var(--dur-instant) var(--curve);
}

.gl-icon-btn:hover,
.gl-icon-btn.is-open {
  background: var(--wash);
  color: var(--ink);
}

.gl-icon-btn:active {
  transform: scale(0.93);
}

.gl-bell-dot {
  position: absolute;
  top: 6px;
  right: 6px;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--err);
  box-shadow: 0 0 0 2px var(--paper);
  pointer-events: none;
}

@media (max-width: 768px) {
  .gl-icon-btn {
    width: 40px;
    height: 40px;
  }

  .gl-bell-dot {
    top: 8px;
    right: 8px;
  }
}

.gl-notif-popover {
  position: fixed;
  width: min(392px, calc(100vw - 24px));
  max-height: min(72dvh, 560px);
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-xl);
  background-color: var(--sheet);
  box-shadow: var(--sh-pop), inset 0 1px 1px var(--hi);
  z-index: var(--z-modal);
  overflow: hidden;
  transform-origin: top right;
}

.gl-notif-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 15px 16px 12px;
  border-bottom: 1px solid var(--rule);
  flex-shrink: 0;
}

.gl-notif-head__copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.gl-notif-head__copy strong {
  font-size: 15px;
  font-weight: 720;
  color: var(--ink);
}

.gl-notif-head__copy small,
.gl-notif-mobile-bar small {
  font-size: 12px;
  color: var(--mut);
}

.gl-notif-head__actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.gl-notif-mark-all {
  border: 0;
  background: transparent;
  color: var(--a);
  font-size: 12px;
  font-weight: 650;
  padding: 5px 8px;
  border-radius: 8px;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, opacity var(--dur-fast) ease;
}

.gl-notif-mark-all:hover:not(:disabled) {
  background: var(--soft);
}

.gl-notif-mark-all:disabled {
  color: var(--dim);
  opacity: 0.6;
  cursor: not-allowed;
}

.gl-notif-icon-mini {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  border: 0;
  background: var(--wash);
  color: var(--mut);
  display: grid;
  place-items: center;
  cursor: pointer;
}

.gl-notif-icon-mini:hover:not(:disabled) {
  color: var(--ink);
  background: var(--tint);
}

.gl-notif-tabs {
  padding: 10px 14px 4px;
  flex-shrink: 0;
}

.gl-notif-mobile-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}

.gl-notif-mobile-tabs {
  margin-bottom: 10px;
}

.gl-notif-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 6px 10px 10px;
  overscroll-behavior: contain;
}

.gl-notif-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.gl-notif-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 6px;
  border-radius: 14px;
  border: 1px solid var(--rule);
  background: var(--paper);
  padding: 2px 6px 2px 2px;
  transition: border-color var(--dur-fast) ease, background-color var(--dur-fast) ease;
}

.gl-notif-item.is-unread {
  border-color: color-mix(in srgb, var(--vivid) 28%, var(--edge));
  background: color-mix(in srgb, var(--soft) 55%, var(--paper));
}

.gl-notif-item:hover {
  border-color: color-mix(in srgb, var(--vivid) 36%, var(--edge));
}

.gl-notif-item__main {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 10px;
  border: 0;
  background: transparent;
  padding: 10px 6px 10px 10px;
  text-align: left;
  cursor: pointer;
}

.gl-notif-item__icon {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  background: var(--wash);
  color: var(--mut);
}

.gl-notif-item__icon.is-warn {
  background: var(--warn-bg);
  color: var(--warn);
}

.gl-notif-item__icon.is-accent {
  background: var(--soft);
  color: var(--icon-accent);
}

.gl-notif-item__icon.is-info {
  background: var(--info-bg);
  color: var(--info);
}

.gl-notif-item__copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.gl-notif-item__title-row {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.gl-notif-item__title-row strong {
  font-size: 13.5px;
  font-weight: 680;
  color: var(--ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gl-notif-count {
  padding: 1px 6px;
  font-size: 10.5px;
  flex-shrink: 0;
}

.gl-notif-unread-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--err);
  flex-shrink: 0;
}

.gl-notif-item__copy small {
  font-size: 12px;
  line-height: 1.45;
  color: var(--mut);
  overflow-wrap: anywhere;
}

.gl-notif-arrow {
  flex-shrink: 0;
}

.gl-notif-dismiss {
  flex-shrink: 0;
  border: 0;
  background: transparent;
  color: var(--dim);
  font-size: 11.5px;
  font-weight: 600;
  padding: 6px 8px;
  border-radius: 8px;
  cursor: pointer;
}

.gl-notif-dismiss:hover:not(:disabled) {
  background: var(--wash);
  color: var(--ink);
}

.gl-notif-dismiss:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.gl-notif-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 32px 20px;
  text-align: center;
  color: var(--mut);
  font-size: 13px;
}

.gl-notif-state p {
  margin: 0;
  line-height: 1.55;
}

.gl-notif-empty-icon {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: var(--ok-bg);
  display: grid;
  place-items: center;
}

.gl-notif-skeletons {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 6px 2px;
}

.gl-notif-skel-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px;
  border-radius: 12px;
  border: 1px solid var(--rule);
}

.gl-notif-skel-icon {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  flex-shrink: 0;
}

.gl-notif-skel-lines {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.gl-notif-foot {
  border-top: 1px solid var(--rule);
  padding: 8px 10px;
  flex-shrink: 0;
}

.gl-notif-foot__btn {
  width: 100%;
  min-height: 36px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--a);
  font-size: 13px;
  font-weight: 660;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease;
}

.gl-notif-foot__btn:hover {
  background: var(--soft);
}

.gl-w-full {
  width: 100%;
}

/* Popover animation */
.gl-popover-enter-active {
  transition: opacity 180ms var(--curve), transform 260ms var(--spring);
}

.gl-popover-leave-active {
  transition: opacity 140ms var(--accel), transform 160ms var(--accel);
}

.gl-popover-enter-from,
.gl-popover-leave-to {
  opacity: 0;
  transform: translateY(-8px) scale(0.96);
}
</style>
