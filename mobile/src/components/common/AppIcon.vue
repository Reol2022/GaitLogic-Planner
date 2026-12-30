<template>
  <!-- #ifdef H5 -->
  <svg
    class="gl-icon"
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    :stroke-width="strokeWidth"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    v-html="svgInner"
  />
  <!-- #endif -->
  <!-- #ifdef MP-WEIXIN -->
  <image
    class="gl-icon-img"
    :style="{ width: size + 'px', height: size + 'px' }"
    :src="dataUri"
    mode="aspectFit"
    aria-hidden="true"
  />
  <!-- #endif -->
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { themeTokens } from '../../services/theme'

const props = withDefaults(
  defineProps<{
    name: string
    size?: number
    strokeWidth?: number
    color?: string
  }>(),
  {
    size: 18,
    strokeWidth: 1.85,
  },
)

const PATHS: Record<string, string> = {
  logo: '<path fill="currentColor" stroke="none" d="M15 2H9a6 6 0 0 0-4.9 2.6L.8 10a6.9 6.9 0 0 0 6 10.4h6.7a6.7 6.7 0 0 0 5.8-3.5L23 9.7H12.5l-2.1 3.8h6l-.4.8a3.1 3.1 0 0 1-2.7 1.7H7a2.45 2.45 0 0 1-2.1-3.7l2.8-4.6A3 3 0 0 1 10 6.4h10.4L22.8 2Z"/>',
  spark: '<path d="M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8Z"/>',
  gilo: '<path stroke-width="2" d="M15.9 4.6a9 9 0 0 0-12.8 9.8L2 21.5l6.6-1.8a9 9 0 0 0 12.3-8.4V6.6M7 12h1.9l2-4.2 2.3 8.1 1.9-4.1h2"/><circle cx="20.7" cy="3" r="2" fill="currentColor" stroke="none"/>',
  home: '<path d="M3 9.5 12 2l9 7.5V20a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z"/>',
  cal: '<rect x="3" y="5" width="18" height="16" rx="4"/><path d="M3 10h18M8 3v4m8-4v4m-9 8h2m3 0h2"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="4"/><path d="M3 10h18M8 3v4m8-4v4"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="3.5"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
  person: '<circle cx="12" cy="7" r="4"/><path d="M4 21a8 7 0 0 1 16 0"/>',
  panel: '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="M9 4v16"/>',
  search: '<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
  back: '<path d="m15 5-7 7 7 7"/>',
  right: '<path d="m9 5 7 7-7 7"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  up: '<path d="M12 19V5m-6 6 6-6 6 6"/>',
  arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  x: '<path d="M6 6l12 12M6 18 18 6"/>',
  tick: '<path d="m5 12 4 4L19 6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  chart: '<path d="M4 20v-7m5 7V5m6 15V9m5 11V3"/>',
  sliders: '<path d="M4 21v-7m0-4V3m8 18v-9m0-4V3m8 18v-5m0-4V3M1 14h6m2-6h6m2 8h6"/>',
  gauge: '<path d="M12 14l4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
  cycle: '<path d="M4 11a8 8 0 0 1 14-4l2 2m0-5v5h-5m5 4a8 8 0 0 1-14 4l-2-2m0 5v-5h5"/>',
  check: '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="m9 12 2 2 4-4"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M12 18v-6m-3 3 3-3 3 3"/>',
  upload: '<path d="M12 16V4m-5 5 5-5 5 5"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
  download: '<path d="M12 4v12m-5-5 5 5 5-5"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
  pulse: '<path d="M2 12h5l3-8 4 16 3-8h5"/>',
  bell: '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9M13.73 21a2 2 0 0 1-3.46 0"/>',
  watch: '<rect x="5" y="5" width="14" height="14" rx="5"/><path d="m8 5 1-3h6l1 3M8 19l1 3h6l-1-3"/>',
  copy: '<rect x="8" y="8" width="13" height="13" rx="3"/><path d="M5 16H4a2 2 0 0 1-2-2V5a3 3 0 0 1 3-3h9a2 2 0 0 1 2 2v1"/>',
  link: '<path d="M10 14l4-4m-6 1-3 3a4 4 0 0 0 5 6l4-4m-4-8 4-4a4 4 0 1 1 6 6l-3 3"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 7v6m0 3h.01"/>',
  medal: '<circle cx="12" cy="14" r="6"/><path d="M8.5 9 6 2h12l-2.5 7"/>',
  rest: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"/>',
  trend: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  tasks: '<path d="M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01"/>',
  feedback: '<path d="M21 12a8 8 0 0 1-8 8H5l-2 2v-6a8 8 0 1 1 18-4Z"/>',
  memory: '<path d="M12 3a7 7 0 0 1 7 7c0 2.5-1.3 4.7-3.3 6l-.7 3H9l-.7-3A7 7 0 0 1 12 3Z"/><path d="M9 22h6"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2m-9 0 1 14h8l1-14"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4m11.4-11.4 1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"/>',
  monitor: '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8m-4-4v4"/>',
  edit: '<path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  flag: '<path d="M4 22V4h13l-2 4 2 4H4"/>',
  shield: '<path d="M12 2l8 4v6c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10V6l8-4Z"/>',
}

const svgInner = computed(() => PATHS[props.name] || PATHS.spark)

// #ifdef MP-WEIXIN
const dataUri = computed(() => {
  const stroke = props.color || themeTokens.value['--a'] || '#171a21'
  const raw = `<svg xmlns="http://www.w3.org/2000/svg" width="${props.size}" height="${props.size}" viewBox="0 0 24 24" fill="none" stroke="${stroke}" stroke-width="${props.strokeWidth}" stroke-linecap="round" stroke-linejoin="round">${svgInner.value.replace(/currentColor/g, stroke)}</svg>`
  return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(raw)
})
// #endif
</script>

<style scoped>
.gl-icon {
  display: block;
  flex-shrink: 0;
}
.gl-icon-img {
  display: block;
  flex-shrink: 0;
}
</style>
