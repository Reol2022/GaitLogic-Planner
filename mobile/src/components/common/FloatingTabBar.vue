<template>
  <!-- 3-layer progressive bottom blur curtain behind floating dock -->
  <view v-if="!hidden && !hideBottomBlur" class="mp-bottom-blur" aria-hidden="true">
    <view class="mp-blur-1" />
    <view class="mp-blur-2" />
    <view class="mp-blur-3" />
  </view>

  <view
    class="mp-dock"
    :class="{ 'is-hidden': hidden, 'is-elevated': elevated }"
    aria-label="主导航"
  >
    <view class="mp-dock-pill" :style="{ transform: pillTransform }" aria-hidden="true" />
    <view
      v-for="(item, idx) in tabs"
      :key="item.path"
      class="mp-dock-item"
      :class="{ 'is-active': idx === activeIndex }"
      @click="switchTo(item, idx)"
    >
      <view class="mp-dock-icon-wrap">
        <AppIcon
          :name="item.icon"
          :size="idx === 2 ? 20 : 19"
          :color="idx === activeIndex ? activeColor : dimColor"
        />
      </view>
      <text class="mp-dock-label">{{ item.label }}</text>
    </view>
  </view>
</template>

<script lang="ts">
import { ref } from 'vue'
const lastActiveIndex = ref<number | null>(null)
</script>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref as localRef } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import AppIcon from './AppIcon.vue'
import { themeTokens } from '../../services/theme'

interface TabItem {
  path: string
  label: string
  icon: string
}

const tabs: TabItem[] = [
  { path: '/pages/today/index', label: '今日', icon: 'home' },
  { path: '/pages/training/index', label: '训练', icon: 'cal' },
  { path: '/pages/coach/index', label: 'Gilo', icon: 'gilo' },
  { path: '/pages/tools/index', label: '工具', icon: 'grid' },
  { path: '/pages/profile/index', label: '我的', icon: 'person' },
]

const props = withDefaults(
  defineProps<{
    active: string
    hidden?: boolean
    hideBottomBlur?: boolean
    elevated?: boolean
  }>(),
  {
    hidden: false,
    hideBottomBlur: false,
    elevated: false,
  },
)

const activeIndex = computed(() => {
  const idx = tabs.findIndex((item) => item.path === props.active)
  return idx >= 0 ? idx : 0
})

const displayIndex = localRef(activeIndex.value)
let animTimer: ReturnType<typeof setTimeout> | undefined

const activeColor = computed(() => themeTokens.value['--a'] || '#a83c07')
const dimColor = computed(() => themeTokens.value['--dim'] || '#737a84')

const pillTransform = computed(() => `translateX(${displayIndex.value * 100}%)`)

function hideNative(): void {
  try {
    uni.hideTabBar?.({ animation: false, fail: () => {} })
  } catch {
    /* ignore unsupported platform call */
  }
}

function animateFromPrevious(): void {
  const target = activeIndex.value
  const prev = lastActiveIndex.value
  if (prev !== null && prev !== target) {
    displayIndex.value = prev
    if (animTimer) clearTimeout(animTimer)
    animTimer = setTimeout(() => {
      displayIndex.value = target
      lastActiveIndex.value = target
    }, 24)
  } else {
    displayIndex.value = target
    lastActiveIndex.value = target
  }
}

function switchTo(item: TabItem, idx: number): void {
  if (idx === activeIndex.value) return
  lastActiveIndex.value = activeIndex.value
  displayIndex.value = idx
  uni.switchTab({ url: item.path })
}

onMounted(() => {
  hideNative()
  animateFromPrevious()
})

onShow(() => {
  hideNative()
  animateFromPrevious()
})

onBeforeUnmount(() => {
  if (animTimer) clearTimeout(animTimer)
})
</script>

<style scoped>
.mp-bottom-blur {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  height: calc(62px + env(safe-area-inset-bottom));
  pointer-events: none;
  z-index: 180;
}
.mp-blur-1,
.mp-blur-2,
.mp-blur-3 {
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  bottom: 0;
  pointer-events: none;
}
.mp-blur-1 {
  top: 22%;
  backdrop-filter: blur(2px);
  -webkit-backdrop-filter: blur(2px);
  background: linear-gradient(to bottom, transparent 0%, var(--bg-52) 100%);
}
.mp-blur-2 {
  top: 48%;
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
  background: linear-gradient(to bottom, transparent 0%, var(--bg-74) 100%);
}
.mp-blur-3 {
  top: 72%;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  background: linear-gradient(to bottom, transparent 0%, var(--bg-78) 68%, var(--bg) 100%);
}

.mp-dock {
  position: fixed;
  left: 14px;
  right: 14px;
  bottom: max(10px, env(safe-area-inset-bottom));
  z-index: 200;
  display: flex;
  flex-direction: row;
  align-items: center;
  padding: 5px;
  border-radius: 42px;
  overflow: hidden;
  background-color: var(--glass);
  background-image: linear-gradient(
    135deg,
    var(--glass-hi-a) 0%,
    transparent 45%,
    transparent 72%,
    var(--glass-hi-b) 100%
  );
  backdrop-filter: blur(24px) saturate(180%);
  -webkit-backdrop-filter: blur(24px) saturate(180%);
  border: 1px solid var(--edge);
  box-shadow:
    inset 0 1px 1px var(--hi),
    inset 0 -1px 2px rgba(0, 0, 0, 0.06),
    0 12px 30px rgba(8, 14, 24, 0.16);
  transition: transform 0.28s var(--gl-curve), opacity 0.22s ease;
}

.mp-dock.is-elevated {
  box-shadow:
    inset 0 1px 1.5px var(--hi),
    inset 0 -1px 2px rgba(0, 0, 0, 0.08),
    0 16px 38px rgba(8, 14, 24, 0.22);
}

.mp-dock.is-hidden {
  transform: translateY(120px);
  opacity: 0;
  pointer-events: none;
}

.mp-dock-pill {
  position: absolute;
  left: 5px;
  top: 5px;
  width: calc((100% - 10px) / 5);
  height: calc(100% - 10px);
  border-radius: 34px;
  background-color: var(--pill-glass);
  box-shadow:
    inset 0 1px 1px var(--hi),
    0 2px 10px var(--vivid-glow);
  transition: transform 0.24s var(--gl-curve), background-color 0.22s ease;
  pointer-events: none;
  z-index: 0;
}

.mp-dock-item {
  position: relative;
  z-index: 1;
  flex: 1;
  min-height: 50px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  border-radius: 30px;
  transition: opacity 0.14s ease;
}

.mp-dock-item:active {
  opacity: 0.86;
}

.mp-dock-icon-wrap {
  display: flex;
  align-items: center;
  justify-content: center;
}

.mp-dock-label {
  font-size: 10px;
  line-height: 12px;
  font-weight: 560;
  color: var(--dim);
  transition: color 0.18s ease;
}

.mp-dock-item.is-active .mp-dock-label {
  color: var(--a);
  font-weight: 720;
}
</style>
