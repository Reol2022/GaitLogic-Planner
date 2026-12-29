<template>
  <GlassNavigation
    :page-title="pageTitle"
    :user-initial="userInitial"
    :is-admin="isAdmin"
    :show-sync="syncAvailable"
    :sync-status="headerSyncStatus"
    :show-back="showMobileBackToMy"
    :todo-count="pendingCount"
    :immersive="isCoachRoute"
    @open-sync="router.push('/data-sync')"
    @back="router.push('/my')"
  >
    <template #mobile-context>
      <button
        v-if="!isDesktop && isCoachRoute"
        type="button"
        class="gl-mobile-ctx-btn"
        aria-label="训练上下文"
        title="训练上下文"
        @click="openContextSheet"
      >
        <AppIcon name="pulse" :size="17" />
        <span class="gl-mobile-ctx-btn__label">上下文</span>
      </button>
    </template>

    <template #notifications>
      <NotificationCenter />
    </template>

    <GarminSmartSyncBanner v-if="currentUser && syncAvailable && !isCoachRoute" :key="currentUser.id" />

    <router-view v-slot="{ Component }">
      <Transition :name="routeTransitionName" mode="out-in">
        <KeepAlive :max="8">
          <component :is="Component" :key="route.path" />
        </KeepAlive>
      </Transition>
    </router-view>

    <SiteFilingFooter v-if="!isCoachRoute" />
  </GlassNavigation>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getCurrentUser } from '@/api/auth'
import { AppIcon, GlassNavigation, useBreakpoints } from '@/design-system'
import { useDeviceSyncSummary } from '@/composables/useDeviceSyncSummary'
import { useNotifications } from '@/composables/useNotifications'
import { useCoachContextDrawer } from '@/composables/useCoachContextDrawer'
import { useRouteTransition } from '@/composables/useRouteTransition'
import NotificationCenter from '@/components/common/NotificationCenter.vue'
import GarminSmartSyncBanner from '@/components/common/GarminSmartSyncBanner.vue'
import SiteFilingFooter from '@/components/SiteFilingFooter.vue'
import type { UserAccount } from '@/types/models'

const route = useRoute()
const router = useRouter()
const { isDesktop } = useBreakpoints()
const { pendingCount, refresh: refreshNotifications, clearLocalState } = useNotifications()
const { openContextSheet } = useCoachContextDrawer()
const { transitionName: routeTransitionName, updateDirection } = useRouteTransition()

const currentUser = ref<UserAccount | null>(null)
const {
  syncAvailable,
  headerSyncStatus,
  refreshDeviceSyncSummary,
  clearDeviceSyncSummary,
} = useDeviceSyncSummary()

const pageTitle = computed(() => String(route.meta.title || 'GaitLogic'))
const displayName = computed(() => currentUser.value?.nickname || currentUser.value?.username || '我')
const userInitial = computed(() => displayName.value.slice(0, 1).toUpperCase())
const isAdmin = computed(() => currentUser.value?.role === 'admin')
const isCoachRoute = computed(() => route.path === '/coach')
const showMobileBackToMy = computed(() => route.query.from === '/my' && route.path !== '/my')

async function loadCurrentUser() {
  try {
    currentUser.value = await getCurrentUser()
    void refreshNotifications(true)
    void refreshDeviceSyncSummary(true)
  } catch {
    currentUser.value = null
    clearDeviceSyncSummary()
    clearLocalState()
  }
}

watch(
  () => route.path,
  (next, prev) => {
    updateDirection(next, prev)
    if (!currentUser.value || !prev) return
    if (
      prev.startsWith('/todos') ||
      prev.startsWith('/data-sync') ||
      prev.startsWith('/workouts') ||
      prev.startsWith('/weekly-review') ||
      prev.startsWith('/adaptive-weekly-review')
    ) {
      void refreshNotifications(true)
    }
    if (prev.startsWith('/data-sync')) {
      void refreshDeviceSyncSummary(true)
    }
  },
)

onMounted(() => {
  void loadCurrentUser()
})
</script>

<style scoped>
.gl-mobile-ctx-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 32px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid var(--edge);
  background: var(--wash);
  color: var(--a);
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
  white-space: nowrap;
  flex-shrink: 0;
  transition: transform var(--dur-instant) var(--curve), background-color var(--dur-fast) ease;
}

.gl-mobile-ctx-btn:active {
  transform: scale(0.95);
}

@media (max-width: 360px) {
  .gl-mobile-ctx-btn {
    width: 36px;
    height: 36px;
    padding: 0;
    justify-content: center;
  }

  .gl-mobile-ctx-btn__label {
    display: none;
  }
}
</style>
