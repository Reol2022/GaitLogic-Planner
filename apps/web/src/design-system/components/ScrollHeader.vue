<template>
  <header class="gl-scroll-header" :class="{ 'is-desktop': isDesktop }">
    <div class="gl-sh-left">
      <template v-if="isDesktop">
        <button
          type="button"
          class="gl-icon-btn"
          :aria-label="sidebarCollapsed ? '展开导航' : '收起导航'"
          @click="$emit('toggleSidebar')"
        >
          <AppIcon name="panel" :size="18" />
        </button>
        <button v-if="showBack" type="button" class="gl-icon-btn" aria-label="返回" @click="$emit('back')">
          <AppIcon name="back" :size="18" />
        </button>
        <Transition name="gl-title-swap" mode="out-in">
          <h1 :key="title" class="gl-sh-title">{{ title }}</h1>
        </Transition>
      </template>

      <template v-else>
        <router-link v-if="showBrand" to="/today" class="gl-mobile-brand" aria-label="GaitLogic">
          <AppIcon name="logo" :size="19" color="var(--vivid)" />
          <span>GaitLogic</span>
        </router-link>
        <template v-else>
          <button v-if="showBack" type="button" class="gl-icon-btn" aria-label="返回" @click="$emit('back')">
            <AppIcon name="back" :size="18" />
          </button>
          <Transition name="gl-title-swap" mode="out-in">
            <h1 :key="title" class="gl-sh-title gl-sh-title--mobile">{{ title }}</h1>
          </Transition>
        </template>
      </template>
    </div>

    <button
      v-if="isDesktop"
      type="button"
      class="gl-search-pill gl-glass gl-glass--frosted"
      @click="$emit('openSearch')"
    >
      <AppIcon name="search" :size="15" />
      <span class="gl-search-pill__text">搜索页面、训练记录或问 Gilo</span>
      <kbd>Ctrl K</kbd>
    </button>

    <div class="gl-sh-right">
      <slot name="actions">
        <slot name="mobile-context" />

        <button
          v-if="isDesktop && showSync"
          type="button"
          class="gl-ctx-pill gl-sync-pill-header"
          :class="syncToneClass"
          :title="`设备同步状态：${syncLabel}（点击管理）`"
          @click="$emit('openSync')"
        >
          <span class="gl-sync-dot" :class="syncToneClass" aria-hidden="true" />
          <span>{{ syncLabel }}</span>
        </button>

        <button
          v-else-if="!isDesktop && showSync && currentPath !== '/coach'"
          type="button"
          class="gl-icon-btn gl-mobile-sync-btn"
          :aria-label="`设备同步（${syncMobileLabel}）`"
          :title="`设备同步：${syncMobileLabel}`"
          @click="$emit('openSync')"
        >
          <AppIcon name="cycle" :size="17" />
          <span class="gl-sync-dot gl-sync-dot--badge" :class="syncToneClass" aria-hidden="true" />
        </button>

        <slot name="notifications" />

        <button
          type="button"
          class="gl-icon-btn gl-theme-toggle-btn"
          :aria-label="isDarkTheme ? '切换为浅色主题' : '切换为深色主题'"
          @click="toggleMode"
        >
          <AppIcon :name="isDarkTheme ? 'sun' : 'moon'" :size="17" class="gl-theme-toggle-icon" />
        </button>

        <button
          type="button"
          class="gl-icon-btn"
          aria-label="主题与玻璃设置"
          @click="$emit('openTheme')"
        >
          <AppIcon name="palette" :size="17" />
        </button>

        <router-link
          v-if="isDesktop && currentPath !== '/coach'"
          to="/coach"
          class="gl-ctx-pill gl-ctx-pill--accent"
        >
          <AppIcon name="gilo" :size="15" />
          <span>问 Gilo</span>
        </router-link>

        <router-link
          v-if="isDesktop"
          to="/my"
          class="gl-avatar-btn"
          aria-label="个人中心"
        >
          {{ userInitial }}
        </router-link>
      </slot>
    </div>
  </header>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useTheme } from '../composables/useTheme'
import AppIcon from './AppIcon.vue'

export interface HeaderSyncStatus {
  label: string
  mobileLabel?: string
  tone: 'ok' | 'warn' | 'idle'
}

const props = defineProps<{
  title: string
  currentPath: string
  isDesktop: boolean
  sidebarCollapsed: boolean
  showBrand?: boolean
  showBack?: boolean
  showSync?: boolean
  syncStatus?: HeaderSyncStatus | null
  userInitial?: string
}>()

const syncLabel = computed(() => props.syncStatus?.label || '设备同步')
const syncMobileLabel = computed(() => props.syncStatus?.mobileLabel || props.syncStatus?.label || '设备同步')
const syncToneClass = computed(() => `is-${props.syncStatus?.tone || 'idle'}`)

defineEmits<{
  toggleSidebar: []
  openSearch: []
  openTheme: []
  openSync: []
  back: []
}>()

const { isDarkTheme, toggleMode } = useTheme()
</script>

<style scoped>
.gl-scroll-header {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: calc(var(--mobile-topbar-h) + var(--safe-top));
  padding: var(--safe-top) 14px 0;
  z-index: var(--z-header);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  background-color: color-mix(in srgb, var(--bg) calc(var(--scroll-p, 0) * 76%), transparent);
  backdrop-filter: blur(calc(var(--scroll-p, 0) * 22px)) saturate(calc(100% + var(--scroll-p, 0) * 70%));
  -webkit-backdrop-filter: blur(calc(var(--scroll-p, 0) * 22px)) saturate(calc(100% + var(--scroll-p, 0) * 70%));
  box-shadow: 0 1px 0 color-mix(in srgb, var(--rule) calc(var(--scroll-p, 0) * 100%), transparent);
  transition: left var(--dur-base) var(--curve);
}

/* Feathered progressive blur skirt below topbar */
.gl-scroll-header::after {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  top: 100%;
  height: 18px;
  pointer-events: none;
  opacity: var(--scroll-p, 0);
  background: linear-gradient(to bottom, var(--bg-52), transparent);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  mask-image: linear-gradient(to bottom, #000 0%, transparent 100%);
  -webkit-mask-image: linear-gradient(to bottom, #000 0%, transparent 100%);
}

.gl-scroll-header.is-desktop {
  left: var(--sidebar-w);
  height: var(--topbar-h);
  padding: 0 26px;
}

.gl-sh-left,
.gl-sh-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-shrink: 0;
}

.gl-sh-title {
  margin: 0;
  font-size: 19px;
  font-weight: 760;
  letter-spacing: -0.025em;
  color: var(--ink);
  white-space: nowrap;
}

.gl-sh-title--mobile {
  font-size: 17.5px;
}

.gl-mobile-brand {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  text-decoration: none;
  color: var(--ink);
  font: italic 900 18.5px/1 Arial, var(--font-sans);
  letter-spacing: -0.055em;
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
  transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease, transform var(--dur-instant) var(--curve);
}

.gl-icon-btn:hover {
  background: var(--wash);
  color: var(--ink);
}

.gl-icon-btn:active {
  opacity: 0.86;
}

.gl-theme-toggle-icon {
  transition: color var(--dur-fast) ease;
}

.gl-theme-toggle-btn:active .gl-theme-toggle-icon {
  opacity: 0.86;
}

.gl-search-pill {
  flex: 1;
  max-width: 380px;
  min-width: 180px;
  height: 38px;
  padding: 0 12px;
  border-radius: 13px;
  color: var(--dim);
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  margin: 0 auto;
  transition: border-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.gl-search-pill:hover {
  border-color: var(--mid);
  color: var(--ink);
}

.gl-search-pill__text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gl-search-pill kbd {
  margin-left: auto;
  padding: 2px 6px;
  border-radius: 6px;
  border: 1px solid var(--rule);
  background: var(--wash);
  font: 600 11px/1.3 var(--font-sans);
  color: var(--mut);
  flex-shrink: 0;
}

.gl-ctx-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 34px;
  padding: 0 13px;
  border-radius: 999px;
  border: 1px solid var(--edge);
  background: var(--glass);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  color: var(--mut);
  font-size: 12.5px;
  font-weight: 600;
  text-decoration: none;
  cursor: pointer;
  white-space: nowrap;
  box-shadow: inset 0 1px 0 var(--hi), var(--sh);
  transition: border-color var(--dur-fast) ease, color var(--dur-fast) ease, transform var(--dur-instant) var(--curve);
}

.gl-ctx-pill:hover {
  border-color: var(--mid);
  color: var(--ink);
}

.gl-ctx-pill:active {
  opacity: 0.86;
}

.gl-ctx-pill--accent {
  background: var(--soft);
  color: var(--a);
  border-color: color-mix(in srgb, var(--vivid) 28%, var(--edge));
}

.gl-sync-pill-header.is-warn {
  color: var(--warn);
  border-color: var(--warn-border);
  background: var(--warn-bg);
}

.gl-sync-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--dim);
  flex-shrink: 0;
}

.gl-sync-dot.is-ok {
  background: var(--ok);
}

.gl-sync-dot.is-warn {
  background: var(--warn);
}

.gl-sync-dot.is-idle {
  background: var(--dim);
}

.gl-mobile-sync-btn {
  position: relative;
}

.gl-sync-dot--badge {
  position: absolute;
  top: 7px;
  right: 7px;
  width: 7px;
  height: 7px;
  box-shadow: 0 0 0 2px var(--paper);
}

.gl-avatar-btn {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  text-decoration: none;
  background: var(--soft);
  border: 1px solid color-mix(in srgb, var(--vivid) 24%, var(--edge));
  color: var(--a);
  font-weight: 760;
  font-size: 13px;
  flex-shrink: 0;
  transition: transform var(--dur-fast) var(--spring);
}

.gl-avatar-btn:hover {
  transform: scale(1.06);
}

@media (max-width: 1180px) {
  .gl-search-pill {
    max-width: 240px;
    min-width: 140px;
  }
}

@media (max-width: 768px) {
  .gl-scroll-header {
    padding: var(--safe-top) 10px 0 12px;
    gap: 6px;
  }

  .gl-sh-right {
    gap: 2px;
  }

  .gl-icon-btn {
    width: 38px;
    height: 38px;
  }
}
</style>
