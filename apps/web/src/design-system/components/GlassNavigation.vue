<template>
  <div
    ref="shellRef"
    class="gl-shell"
    :class="{ 'is-desktop': isDesktop, 'is-collapsed': isDesktop && sidebarCollapsed, 'is-immersive': immersive }"
    :style="{ '--sidebar-w': sidebarWidth }"
  >
    <DesktopSidebar
      v-if="isDesktop"
      :items="navItems"
      :active-nav="activeNav"
      :current-path="route.path"
      :collapsed="sidebarCollapsed"
      :todo-count="todoCount"
      :is-admin="isAdmin"
      @toggle-collapse="toggleSidebar"
      @open-theme="themeOpen = true"
    />

    <ScrollHeader
      :title="pageTitle"
      :current-path="route.path"
      :is-desktop="isDesktop"
      :sidebar-collapsed="sidebarCollapsed"
      :show-brand="!isDesktop && route.path === '/today'"
      :show-back="showBack"
      :show-sync="showSync"
      :user-initial="userInitial"
      @toggle-sidebar="toggleSidebar"
      @open-search="openSearch"
      @open-theme="themeOpen = true"
      @open-sync="$emit('openSync')"
      @back="$emit('back')"
    />

    <!-- Single persistent scroll stage so router-view/KeepAlive NEVER unmounts across breakpoints -->
    <main
      ref="scrollRef"
      class="gl-scroll-stage"
      :class="{ 'gl-scroll-stage--immersive': immersive }"
    >
      <div class="gl-stage-inner" :class="{ 'gl-stage-inner--immersive': immersive }">
        <slot />
      </div>
    </main>

    <MobileTabBar
      v-if="!isDesktop"
      :items="navItems"
      :active-nav="activeNav"
      :hide-bottom-blur="immersive"
    />

    <!-- Desktop Ctrl+K Command Palette -->
    <Dialog v-model="searchOpen" title="快捷导航" width="520px">
      <div class="gl-cmd-input-wrap">
        <AppIcon name="search" :size="16" color="var(--dim)" />
        <input
          ref="searchInputRef"
          v-model="searchQuery"
          type="text"
          class="gl-cmd-input"
          placeholder="搜索页面、训练工具或跳转到 Gilo…"
          @keydown.enter.prevent="jumpFirstMatch"
        />
        <kbd>Esc</kbd>
      </div>
      <div class="gl-cmd-list">
        <button
          v-for="item in filteredLinks"
          :key="item.path"
          type="button"
          class="gl-cmd-row"
          @click="navigateTo(item.path)"
        >
          <AppIcon :name="item.icon" :size="16" />
          <span>{{ item.label }}</span>
          <AppIcon name="right" :size="14" color="var(--dim)" class="gl-cmd-arrow" />
        </button>
        <p v-if="!filteredLinks.length" class="gl-cmd-empty">没有找到匹配的页面。</p>
      </div>
    </Dialog>

    <!-- Appearance & Glass Tier Panel (Dialog on desktop, BottomSheet on mobile) -->
    <Dialog v-if="isDesktop" v-model="themeOpen" title="外观与玻璃材质" width="440px">
      <ThemeQuickPanel />
    </Dialog>
    <BottomSheet v-else v-model="themeOpen" title="外观与玻璃材质">
      <ThemeQuickPanel />
    </BottomSheet>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useBreakpoints } from '../composables/useBreakpoints'
import { useScrollProgress } from '../composables/useScrollProgress'
import DesktopSidebar, { type NavItem } from './DesktopSidebar.vue'
import MobileTabBar from './MobileTabBar.vue'
import ScrollHeader from './ScrollHeader.vue'
import Dialog from './Dialog.vue'
import BottomSheet from './BottomSheet.vue'
import ThemeQuickPanel from './ThemeQuickPanel.vue'
import AppIcon, { type IconName } from './AppIcon.vue'

const props = withDefaults(
  defineProps<{
    pageTitle: string
    userInitial?: string
    isAdmin?: boolean
    showSync?: boolean
    showBack?: boolean
    todoCount?: number
    immersive?: boolean
  }>(),
  {
    userInitial: '我',
    isAdmin: false,
    showSync: false,
    showBack: false,
    todoCount: 0,
    immersive: false,
  },
)

defineEmits<{
  openSync: []
  back: []
}>()

const route = useRoute()
const router = useRouter()
const { isDesktop } = useBreakpoints()

const shellRef = ref<HTMLElement | null>(null)
const scrollRef = ref<HTMLElement | null>(null)
const { reset: resetScroll } = useScrollProgress(scrollRef, shellRef)

const SIDEBAR_KEY = 'gaitlogic.web.sidebar.collapsed'
const sidebarCollapsed = ref(
  typeof window !== 'undefined' ? window.localStorage.getItem(SIDEBAR_KEY) === '1' : false,
)

const sidebarWidth = computed(() => {
  if (!isDesktop.value) return '0px'
  return sidebarCollapsed.value ? '74px' : '232px'
})

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value
  try {
    window.localStorage.setItem(SIDEBAR_KEY, sidebarCollapsed.value ? '1' : '0')
  } catch {
    /* ignore */
  }
}

const navItems: NavItem[] = [
  { label: '今日工作台', shortLabel: '今日', path: '/today', icon: 'home' },
  { label: '训练中心', shortLabel: '训练', path: '/training-calendar', icon: 'cal' },
  { label: 'Gilo 洛教练', shortLabel: 'Gilo', path: '/coach', icon: 'gilo' },
  { label: '训练工具箱', shortLabel: '工具', path: '/pace-calculator', icon: 'grid' },
  { label: '我的与设置', shortLabel: '我的', path: '/my', icon: 'person' },
]

const activeNav = computed(() => {
  const path = route.path
  if (path === '/today' || path === '/') return '/today'
  if (path.startsWith('/coach')) return '/coach'
  if (
    ['/training-calendar', '/training-plan', '/cycles', '/blocks', '/workouts', '/dashboard', '/weekly-review', '/adaptive-weekly-review'].some(
      (p) => path === p || path.startsWith(p + '/'),
    )
  ) {
    return '/training-calendar'
  }
  if (['/pace-calculator', '/pace-rules', '/ai-plan', '/data-management', '/plan-imports', '/workout-import', '/training-readiness', '/runner-state'].some((p) => path === p || path.startsWith(p + '/'))) {
    return '/pace-calculator'
  }
  return '/my'
})

const quickLinks: Array<{ label: string; path: string; icon: IconName }> = [
  { label: '今日工作台', path: '/today', icon: 'home' },
  { label: 'Gilo 洛教练', path: '/coach', icon: 'gilo' },
  { label: '训练日历', path: '/training-calendar', icon: 'cal' },
  { label: '训练统计 Dashboard', path: '/dashboard', icon: 'chart' },
  { label: '训练计划中心', path: '/training-plan', icon: 'check' },
  { label: '训练周期管理', path: '/cycles', icon: 'cycle' },
  { label: '负荷与恢复', path: '/training-readiness', icon: 'pulse' },
  { label: '训练状态', path: '/runner-state', icon: 'gauge' },
  { label: '每周复盘与自适应调整', path: '/adaptive-weekly-review', icon: 'sliders' },
  { label: 'AI 制定计划', path: '/ai-plan', icon: 'spark' },
  { label: '配速计算器', path: '/pace-calculator', icon: 'gauge' },
  { label: '配速规则', path: '/pace-rules', icon: 'sliders' },
  { label: '数据与导入导出', path: '/data-management', icon: 'file' },
  { label: '设备与同步', path: '/data-sync', icon: 'watch' },
  { label: '待办中心', path: '/todos', icon: 'bell' },
  { label: '洛教练记忆', path: '/runner-memory', icon: 'spark' },
  { label: '我的与设置', path: '/my', icon: 'person' },
]

const searchOpen = ref(false)
const searchQuery = ref('')
const searchInputRef = ref<HTMLInputElement | null>(null)
const themeOpen = ref(false)

const filteredLinks = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return quickLinks
  return quickLinks.filter((item) => item.label.toLowerCase().includes(q) || item.path.toLowerCase().includes(q))
})

function openSearch() {
  searchOpen.value = true
  searchQuery.value = ''
  nextTick(() => searchInputRef.value?.focus())
}

function navigateTo(path: string) {
  searchOpen.value = false
  if (route.path !== path) void router.push(path)
}

function jumpFirstMatch() {
  if (filteredLinks.value[0]) navigateTo(filteredLinks.value[0].path)
}

function onGlobalKeydown(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && isDesktop.value) {
    event.preventDefault()
    if (searchOpen.value) {
      searchOpen.value = false
    } else {
      openSearch()
    }
  }
}

watch(
  () => route.path,
  () => {
    if (scrollRef.value && !props.immersive) scrollRef.value.scrollTop = 0
    resetScroll()
  },
)

onMounted(() => {
  window.addEventListener('keydown', onGlobalKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onGlobalKeydown)
})
</script>

<style scoped>
.gl-shell {
  position: relative;
  width: 100%;
  height: 100dvh;
  z-index: var(--z-stage);
  overflow: hidden;
  transform-origin: center 18%;
  transition: transform 320ms var(--curve), border-radius 320ms var(--curve), filter 320ms var(--curve);
}

/* CRITICAL: Scroll stage spans full viewport height behind fixed glass header & bottom dock */
.gl-scroll-stage {
  position: relative;
  width: 100%;
  height: 100%;
  overflow-y: auto;
  overflow-x: hidden;
  overscroll-behavior-y: contain;
  padding-top: calc(var(--mobile-topbar-h) + var(--safe-top) + 6px);
  padding-bottom: calc(96px + var(--safe-bottom));
  padding-left: 0;
  transition: padding-left var(--dur-base) var(--curve);
}

.gl-shell.is-desktop .gl-scroll-stage {
  padding-left: var(--sidebar-w);
  padding-top: calc(var(--topbar-h) + 8px);
  padding-bottom: 36px;
}

.gl-scroll-stage--immersive {
  overflow: hidden;
  padding-bottom: 0;
}

.gl-shell.is-desktop .gl-scroll-stage--immersive {
  padding-bottom: 0;
}

.gl-stage-inner {
  width: 100%;
  max-width: var(--stage-max);
  margin: 0 auto;
  padding: 6px 16px 24px;
}

.gl-shell.is-desktop .gl-stage-inner {
  padding: 8px 26px 24px;
}

.gl-stage-inner--immersive,
.gl-shell.is-desktop .gl-stage-inner--immersive {
  max-width: 1600px;
  height: 100%;
  padding: 0;
}

@media (max-width: 359px) {
  .gl-stage-inner {
    padding: 4px 12px 20px;
  }
}

.gl-cmd-input-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  border-radius: 12px;
  background: var(--wash);
  border: 1px solid var(--rule);
  margin-bottom: 10px;
}

.gl-cmd-input {
  flex: 1;
  border: 0;
  outline: 0;
  background: transparent;
  font-size: 14px;
  color: var(--ink);
}

.gl-cmd-input-wrap kbd {
  padding: 2px 6px;
  border-radius: 6px;
  border: 1px solid var(--rule);
  background: var(--paper);
  font-size: 11px;
  color: var(--mut);
}

.gl-cmd-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  max-height: 52vh;
  overflow: auto;
}

.gl-cmd-row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 0;
  border-radius: 11px;
  background: transparent;
  color: var(--ink);
  font-size: 13.5px;
  font-weight: 560;
  text-align: left;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.gl-cmd-row:hover {
  background: var(--soft);
  color: var(--a);
}

.gl-cmd-arrow {
  margin-left: auto;
}

.gl-cmd-empty {
  margin: 18px 0;
  text-align: center;
  color: var(--mut);
  font-size: 13px;
}
</style>

<style>
/* Depth scale effect when BottomSheet is open (unscoped so html class always binds reliably) */
html.gl-sheet-is-open .gl-shell {
  transform: scale(calc(1 - var(--sheet-drag-p, 1) * 0.042));
  border-radius: calc(var(--sheet-drag-p, 1) * 24px);
  filter: brightness(calc(1 - var(--sheet-drag-p, 1) * 0.1));
}

html.gl-sheet-dragging .gl-shell {
  transition: none;
}
</style>
