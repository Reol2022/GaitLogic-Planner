<template>
  <aside
    class="gl-sidebar gl-glass gl-glass--frosted"
    :class="{ 'is-collapsed': collapsed }"
    aria-label="主导航"
  >
    <router-link to="/today" class="gl-sidebar__brand" aria-label="GaitLogic 首页">
      <AppIcon name="logo" :size="22" color="var(--vivid)" />
      <span class="gl-sidebar__wordmark">GaitLogic</span>
    </router-link>

    <nav class="gl-sidebar__nav" :style="{ '--side-idx': String(activeIndex) }">
      <span v-if="activeIndex >= 0" class="gl-side-indicator" aria-hidden="true" />
      <router-link
        v-for="item in items"
        :key="item.path"
        :to="item.path"
        class="gl-side-link"
        :class="{ 'is-active': activeNav === item.path }"
        :title="item.label"
        :aria-current="activeNav === item.path ? 'page' : undefined"
      >
        <AppIcon :name="item.icon" :size="19" />
        <span class="gl-side-link__label">{{ item.label }}</span>
      </router-link>
    </nav>

    <div class="gl-sidebar__foot">
      <router-link
        to="/todos"
        class="gl-side-link"
        :class="{ 'is-active': currentPath === '/todos' }"
        title="待办中心"
      >
        <AppIcon name="bell" :size="18" />
        <span class="gl-side-link__label">待办中心</span>
        <span v-if="todoCount > 0" class="gl-side-badge">{{ todoCount > 99 ? '99+' : todoCount }}</span>
      </router-link>

      <button type="button" class="gl-side-link" title="外观与玻璃材质" @click="$emit('openTheme')">
        <AppIcon name="palette" :size="18" />
        <span class="gl-side-link__label">外观主题</span>
      </button>

      <a
        v-if="isAdmin"
        href="/admin.html#/"
        class="gl-side-link"
        title="管理控制台"
      >
        <AppIcon name="shield" :size="18" />
        <span class="gl-side-link__label">管理控制台</span>
      </a>

      <button
        type="button"
        class="gl-side-link"
        :title="collapsed ? '展开侧栏' : '收起侧栏'"
        :aria-label="collapsed ? '展开侧栏' : '收起侧栏'"
        @click="$emit('toggleCollapse')"
      >
        <AppIcon name="panel" :size="18" />
        <span class="gl-side-link__label">{{ collapsed ? '展开侧栏' : '收起侧栏' }}</span>
      </button>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppIcon, { type IconName } from './AppIcon.vue'

export interface NavItem {
  label: string
  shortLabel: string
  path: string
  icon: IconName
}

const props = withDefaults(
  defineProps<{
    items: NavItem[]
    activeNav: string
    currentPath: string
    collapsed: boolean
    todoCount?: number
    isAdmin?: boolean
  }>(),
  {
    todoCount: 0,
    isAdmin: false,
  },
)

const activeIndex = computed(() => props.items.findIndex((item) => item.path === props.activeNav))

defineEmits<{
  toggleCollapse: []
  openTheme: []
}>()
</script>

<style scoped>
.gl-sidebar {
  position: fixed;
  top: 0;
  bottom: 0;
  left: 0;
  width: var(--sidebar-w);
  z-index: var(--z-sidebar);
  display: flex;
  flex-direction: column;
  padding: 0 12px 14px;
  border-width: 0 1px 0 0;
  border-radius: 0;
  background-color: var(--sheet);
  box-shadow: inset -1px 0 0 var(--hi), 4px 0 24px rgba(10, 18, 28, 0.04);
  transition: width var(--dur-base) var(--curve);
  overflow: hidden;
}

.gl-sidebar__brand {
  height: var(--topbar-h);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 0 10px;
  text-decoration: none;
  color: var(--ink);
  white-space: nowrap;
}

.gl-sidebar__wordmark {
  font: italic 900 20px/1 Arial, var(--font-sans);
  letter-spacing: -0.055em;
  transition: opacity var(--dur-fast) ease, width var(--dur-fast) ease;
}

.gl-sidebar__nav {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 8px;
  flex: 1;
  overflow-y: auto;
}

.gl-side-indicator {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 43px;
  border-radius: 13px;
  background: var(--soft);
  box-shadow: inset 0 1px 0 var(--hi);
  transform: translateY(calc(var(--side-idx, 0) * 47px));
  transition: transform var(--dur-base) var(--curve), background-color var(--dur-theme) var(--curve);
  pointer-events: none;
  z-index: 0;
}

.gl-sidebar__foot {
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.gl-side-link {
  position: relative;
  z-index: 1;
  width: 100%;
  min-height: 43px;
  padding: 0 12px;
  border-radius: 13px;
  border: 0;
  background: transparent;
  color: var(--mut);
  font-size: 13.5px;
  font-weight: 560;
  text-decoration: none;
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  white-space: nowrap;
  transition:
    background-color var(--dur-fast) ease,
    color var(--dur-fast) ease,
    transform var(--dur-instant) var(--curve);
}

.gl-side-link:hover {
  background: var(--wash);
  color: var(--ink);
}

.gl-side-link:active {
  opacity: 0.86;
}

.gl-side-link.is-active {
  color: var(--a);
  font-weight: 680;
}

.gl-side-link__label {
  overflow: hidden;
  text-overflow: ellipsis;
  transition: opacity var(--dur-fast) ease;
}

.gl-side-badge {
  margin-left: auto;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  background: var(--vivid);
  color: var(--on);
  font-size: 11px;
  font-weight: 700;
  display: grid;
  place-items: center;
}

.gl-sidebar.is-collapsed .gl-sidebar__wordmark,
.gl-sidebar.is-collapsed .gl-side-link__label,
.gl-sidebar.is-collapsed .gl-side-badge {
  opacity: 0;
  width: 0;
  overflow: hidden;
  pointer-events: none;
}

.gl-sidebar.is-collapsed .gl-sidebar__brand,
.gl-sidebar.is-collapsed .gl-side-link {
  justify-content: center;
  padding: 0;
  gap: 0;
}
</style>
