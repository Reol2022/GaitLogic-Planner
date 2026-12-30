<template>
  <section
    class="gl-training-card"
    :class="[`gl-training-card--${variant}`, { 'gl-training-card--linked': linked, 'gl-training-card--clickable': clickable }]"
  >
    <!-- Animated SVG Track Decoration for Hero Workout Card -->
    <svg
      v-if="showTrack"
      class="gl-training-card__track"
      viewBox="0 0 260 220"
      width="260"
      height="220"
      fill="none"
      aria-hidden="true"
    >
      <g transform="rotate(-24 150 104)">
        <path
          v-for="i in 9"
          :key="i"
          :class="{ 'gl-lane-active': i === 5 }"
          :d="lanePath(i - 1)"
          :stroke="i === 5 ? 'var(--vivid)' : 'currentColor'"
          :stroke-width="i === 5 ? 4.5 : 0.9"
          :opacity="i === 5 ? 0.95 : 0.24"
        />
      </g>
    </svg>

    <slot />
  </section>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    variant?: 'default' | 'hero' | 'tinted' | 'dark-hero'
    showTrack?: boolean
    linked?: boolean
    clickable?: boolean
  }>(),
  {
    variant: 'default',
    showTrack: false,
    linked: false,
    clickable: false,
  },
)

function lanePath(index: number): string {
  const r = 28 + 11 * index
  return `M-70 ${100 + r}H155a${r} ${r} 0 1 0 0 -${2 * r}H-70`
}
</script>

<style scoped>
.gl-training-card {
  position: relative;
  isolation: isolate;
  width: 100%;
  min-width: 0;
  padding: 18px 20px;
  border-radius: var(--radius-lg);
  border: 1px solid var(--edge);
  background: var(--paper);
  box-shadow: inset 0 1px 0 var(--hi), var(--sh);
  transition:
    transform var(--dur-fast) var(--curve),
    border-color var(--dur-fast) ease,
    box-shadow var(--dur-base) var(--curve),
    background-color var(--dur-fast) ease;
}

.gl-training-card--hero {
  overflow: hidden;
  background: var(--card-tint);
  border-radius: 24px 24px 20px 20px;
}

.gl-training-card--tinted {
  background: var(--soft);
  border-color: color-mix(in srgb, var(--vivid) 18%, var(--edge));
}

.gl-training-card--dark-hero {
  background: var(--hero-bg);
  color: var(--hero-ink);
  border-color: var(--hero-rule);
  box-shadow: 0 10px 28px rgba(10, 16, 24, 0.16);
}

.gl-training-card--linked {
  box-shadow: 0 0 0 1.5px var(--mid), inset 0 1px 0 var(--hi), var(--sh);
}

.gl-training-card--clickable {
  cursor: pointer;
}

.gl-training-card--clickable:hover {
  transform: translateY(-1.5px);
  border-color: var(--mid);
  box-shadow: inset 0 1px 0 var(--hi), 0 10px 26px rgba(10, 18, 28, 0.08);
}

.gl-training-card__track {
  position: absolute;
  top: 12px;
  right: -34px;
  width: 66%;
  height: 188px;
  z-index: -1;
  color: var(--mut);
  pointer-events: none;
  mask-image: linear-gradient(90deg, transparent 0%, #000 46%), linear-gradient(180deg, transparent 0%, #000 18%, #000 72%, transparent 100%);
  -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 46%), linear-gradient(180deg, transparent 0%, #000 18%, #000 72%, transparent 100%);
  mask-composite: intersect;
  -webkit-mask-composite: source-in;
}

.gl-lane-active {
  stroke-dasharray: 520;
  stroke-dashoffset: 520;
  animation: gl-draw-lane 0.92s var(--curve) forwards;
}

@media (max-width: 767px) {
  .gl-training-card {
    padding: 15px 16px;
  }
}
</style>
