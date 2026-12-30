<template>
  <view class="product-header" :style="{ paddingTop: top + 'px', paddingRight: inset + 'px', minHeight: height + 'px' }">
    <slot>
      <BrandMark v-if="brand"/>
      <text v-else class="brand-word">{{ title }}</text>
    </slot>
  </view>
</template>
<script setup lang="ts">
import BrandMark from './BrandMark.vue'
import { ref, onMounted, onUnmounted } from 'vue'
withDefaults(defineProps<{ title: string; brand?: boolean }>(), { brand: false })
const top = ref(0)
const inset = ref(0)
const height = ref(42)
function fitHeader(): void {
  if (typeof uni === 'undefined' || typeof uni.getWindowInfo !== 'function') return
  const info = uni.getWindowInfo()
  top.value = Math.max(info.statusBarHeight ?? 0, info.safeArea?.top ?? 0)
  height.value = top.value + 36
  // #ifdef MP-WEIXIN
  if (typeof uni.getMenuButtonBoundingClientRect === 'function') {
    const menu = uni.getMenuButtonBoundingClientRect()
    if (menu.bottom > menu.top && menu.left > 0) {
      top.value = Math.max(top.value, menu.top)
      height.value = menu.bottom + 4
      inset.value = Math.max(0, info.windowWidth - menu.left + 8)
    }
  }
  // #endif
}
fitHeader()
onMounted(() => { fitHeader(); uni.onWindowResize?.(fitHeader) })
onUnmounted(() => uni.offWindowResize?.(fitHeader))
</script>
<style scoped>
.product-header { display:flex; flex-direction:column; justify-content:center; box-sizing:border-box; padding-bottom:6px; }
.brand-lockup { display:flex; flex-direction:row; }
.brand-word { font-size:21px; line-height:28px; font-weight:700; color:var(--tone-text); }
.brand-accent { color:var(--tone-primary); }
</style>
