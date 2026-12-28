<template>
  <GlassNavigation
    :page-title="pageTitle"
    :user-initial="userInitial"
    :is-admin="isAdmin"
    :show-sync="garminSyncVisible"
    :show-back="showMobileBackToMy"
    :immersive="isCoachRoute"
    @open-sync="router.push('/data-sync')"
    @back="router.push('/my')"
  >
    <GarminSmartSyncBanner v-if="currentUser && garminSyncVisible && !isCoachRoute" :key="currentUser.id" />

    <router-view v-slot="{ Component }">
      <Transition name="gl-route" mode="out-in">
        <KeepAlive>
          <component :is="Component" :key="route.path" />
        </KeepAlive>
      </Transition>
    </router-view>

    <SiteFilingFooter v-if="!isCoachRoute" />
  </GlassNavigation>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getCurrentUser } from '@/api/auth'
import { listDataSyncProviders } from '@/api/dataSync'
import { GlassNavigation } from '@/design-system'
import GarminSmartSyncBanner from '@/components/common/GarminSmartSyncBanner.vue'
import SiteFilingFooter from '@/components/SiteFilingFooter.vue'
import type { UserAccount } from '@/types/models'

const route = useRoute()
const router = useRouter()
const currentUser = ref<UserAccount | null>(null)
const garminSyncVisible = ref(false)

const pageTitle = computed(() => String(route.meta.title || 'GaitLogic'))
const displayName = computed(() => currentUser.value?.nickname || currentUser.value?.username || '我')
const userInitial = computed(() => displayName.value.slice(0, 1).toUpperCase())
const isAdmin = computed(() => currentUser.value?.role === 'admin')
const isCoachRoute = computed(() => route.path === '/coach')
const showMobileBackToMy = computed(() => route.query.from === '/my' && route.path !== '/my')

async function loadCurrentUser() {
  try {
    currentUser.value = await getCurrentUser()
    await loadGarminFeatureVisibility()
  } catch {
    currentUser.value = null
    garminSyncVisible.value = false
  }
}

async function loadGarminFeatureVisibility() {
  try {
    await listDataSyncProviders(true)
    garminSyncVisible.value = true
  } catch {
    garminSyncVisible.value = false
  }
}

onMounted(() => {
  void loadCurrentUser()
})
</script>
