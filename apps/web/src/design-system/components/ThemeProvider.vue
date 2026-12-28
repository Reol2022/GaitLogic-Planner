<template>
  <div class="gl-theme-root" :data-theme="isDarkTheme ? 'dark' : 'light'" :data-glass-tier="preference.glassTier">
    <!-- Hidden SVG filter definition for optional Tier-3 liquid optical refraction -->
    <svg class="gl-svg-defs" width="0" height="0" aria-hidden="true" focusable="false">
      <defs>
        <filter id="gl-liquid-refract" x="-8%" y="-8%" width="116%" height="116%" color-interpolation-filters="sRGB">
          <feTurbulence type="fractalNoise" baseFrequency="0.014 0.022" numOctaves="2" seed="7" result="noise" />
          <feGaussianBlur in="noise" stdDeviation="2.2" result="softNoise" />
          <feDisplacementMap in="SourceGraphic" in2="softNoise" scale="3.5" xChannelSelector="R" yChannelSelector="G" />
        </filter>
      </defs>
    </svg>

    <AmbientOrbs />
    <slot />
  </div>
</template>

<script setup lang="ts">
import { useTheme } from '../composables/useTheme'
import AmbientOrbs from './AmbientOrbs.vue'

const { preference, isDarkTheme } = useTheme()
</script>

<style scoped>
.gl-theme-root {
  position: relative;
  width: 100%;
  height: 100%;
  overflow: hidden;
  background-color: var(--bg);
  color: var(--ink);
  isolation: isolate;
}

.gl-svg-defs {
  position: absolute;
  width: 0;
  height: 0;
  overflow: hidden;
  pointer-events: none;
}
</style>
