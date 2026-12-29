<template>
  <!-- 3-layer progressive bottom blur curtain sits behind the floating capsule dock -->
  <div v-if="!hideBottomBlur" class="gl-bottom-blur" aria-hidden="true">
    <div class="gl-bottom-blur__layer gl-bottom-blur__layer--1" />
    <div class="gl-bottom-blur__layer gl-bottom-blur__layer--2" />
    <div class="gl-bottom-blur__layer gl-bottom-blur__layer--3" />
  </div>

  <nav
    ref="dockRef"
    class="gl-mobile-dock gl-glass gl-glass-interactive"
    :class="`gl-glass--${preference.glassTier}`"
    :style="dockStyle"
    aria-label="移动端主导航"
    @pointermove="onPointerMove"
    @pointerleave="onPointerLeave"
  >
    <span class="gl-mobile-dock__pill" aria-hidden="true" />
    <router-link
      v-for="(item, idx) in items"
      :key="item.path"
      :to="item.path"
      class="gl-mobile-dock__item"
      :class="{ 'is-active': idx === activeIndex, 'is-center': idx === 2 }"
      :aria-current="idx === activeIndex ? 'page' : undefined"
    >
      <AppIcon :name="item.icon" :size="idx === 2 ? 20 : 19" />
      <span>{{ item.shortLabel }}</span>
    </router-link>
  </nav>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useTheme } from '../composables/useTheme'
import AppIcon from './AppIcon.vue'
import type { NavItem } from './DesktopSidebar.vue'

const props = withDefaults(
  defineProps<{
    items: NavItem[]
    activeNav: string
    hideBottomBlur?: boolean
  }>(),
  {
    hideBottomBlur: false,
  },
)

const { preference } = useTheme()
const dockRef = ref<HTMLElement | null>(null)

const activeIndex = computed(() => {
  const idx = props.items.findIndex((item) => item.path === props.activeNav)
  return idx >= 0 ? idx : 0
})

const dockStyle = computed(() => ({
  '--dock-n': String(Math.max(1, props.items.length)),
  '--at': String(activeIndex.value),
}))

function onPointerMove(event: PointerEvent) {
  if (!dockRef.value) return
  const rect = dockRef.value.getBoundingClientRect()
  if (!rect.width || !rect.height) return
  dockRef.value.style.setProperty('--mx', `${(event.clientX - rect.left).toFixed(1)}px`)
  dockRef.value.style.setProperty('--my', `${(event.clientY - rect.top).toFixed(1)}px`)
  dockRef.value.style.setProperty('--glow', '1')
}

function onPointerLeave() {
  dockRef.value?.style.setProperty('--glow', '0')
}
</script>

<style scoped>
.gl-mobile-dock {
  position: fixed;
  left: 14px;
  right: 14px;
  bottom: var(--safe-bottom);
  z-index: var(--z-dock);
  padding: 5px;
  border-radius: 42px;
  display: flex;
  align-items: center;
  overflow: hidden;
  --dock-n: 5;
  --at: 0;
  box-shadow:
    inset 0 1px 1px var(--hi),
    inset 0 -1px 2px rgba(0, 0, 0, 0.06),
    0 calc(10px + var(--scroll-p, 0) * 6px) calc(24px + var(--scroll-p, 0) * 14px) rgba(8, 14, 24, calc(0.12 + var(--scroll-p, 0) * 0.07));
  transition: box-shadow var(--dur-fast) var(--curve), border-color var(--dur-fast) ease, background-color var(--dur-theme) var(--curve);
}

.gl-mobile-dock__pill {
  position: absolute;
  left: 5px;
  top: 5px;
  width: calc((100% - 10px) / var(--dock-n));
  height: calc(100% - 10px);
  border-radius: 34px;
  background: var(--pill-glass);
  box-shadow:
    inset 0 1px 1.5px var(--hi),
    inset 0 -1px 2px rgba(0, 0, 0, 0.06),
    0 2px 12px var(--vivid-glow);
  transform: translateX(calc(var(--at) * 100%));
  transition: transform var(--dur-base) var(--curve), background-color var(--dur-theme) var(--curve), box-shadow var(--dur-theme) var(--curve);
  pointer-events: none;
  z-index: 0;
}

.gl-mobile-dock__item {
  flex: 1;
  position: relative;
  z-index: 1;
  min-height: 48px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2.5px;
  border-radius: 28px;
  text-decoration: none;
  color: var(--mut);
  font-size: 11px;
  font-weight: 550;
  transition: color var(--dur-fast) ease, opacity var(--dur-micro) ease;
}

.gl-mobile-dock__item:active {
  opacity: 0.86;
}

.gl-mobile-dock__item.is-active {
  color: var(--a);
  font-weight: 680;
}

.gl-mobile-dock__item.is-center {
  color: var(--ink);
  font-weight: 700;
}

.gl-mobile-dock__item.is-center.is-active {
  color: var(--a);
}

@media (max-width: 359px) {
  .gl-mobile-dock {
    left: 10px;
    right: 10px;
    padding: 4px;
  }

  .gl-mobile-dock__item {
    min-height: 46px;
    font-size: 10.5px;
  }
}
</style>
