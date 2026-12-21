<template>
  <span class="gilo-avatar" :class="{ 'is-active': active, 'is-hero': hero }" aria-hidden="true">
    <span class="gilo-orbit" />
    <span class="gilo-core">
      <svg viewBox="0 0 48 48" fill="none">
        <path
          d="M32 15a13 13 0 1 0 3 17V24H24"
          stroke="currentColor"
          stroke-width="3.6"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
        <path
          d="m28 11 7 3-5 5"
          stroke="currentColor"
          stroke-width="2.5"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </span>
    <span v-if="hero" class="gilo-satellite satellite-one" />
    <span v-if="hero" class="gilo-satellite satellite-two" />
  </span>
</template>

<script setup lang="ts">
defineProps<{ active?: boolean; hero?: boolean }>();
</script>

<style scoped>
.gilo-avatar {
  position: relative;
  display: inline-grid;
  width: 32px;
  height: 32px;
  flex-shrink: 0;
  place-items: center;
  isolation: isolate;
}

.gilo-core {
  position: relative;
  display: grid;
  width: 88%;
  height: 88%;
  place-items: center;
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 10px;
  color: #ffffff;
  background: linear-gradient(135deg, #0f172a 0%, #1976d2 58%, #0d9488 100%);
  box-shadow: 0 3px 10px rgba(15, 23, 42, 0.16);
  overflow: hidden;
}

.gilo-core svg {
  width: 74%;
  height: 74%;
}

.gilo-orbit {
  position: absolute;
  inset: -2px;
  border: 1px solid rgba(13, 148, 136, 0.34);
  border-radius: 12px;
}

.is-active .gilo-orbit {
  animation: gilo-pulse-ring 2.2s ease-in-out infinite;
}

.is-hero {
  width: 80px;
  height: 80px;
  margin: 8px auto 18px;
}

.is-hero .gilo-core {
  border-radius: 22px;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.18);
}

.is-hero .gilo-orbit {
  inset: -6px;
  border-radius: 26px;
  border-color: rgba(25, 118, 210, 0.28);
}

.gilo-satellite {
  position: absolute;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #0d9488;
}

.satellite-one {
  top: 2px;
  right: -10px;
}

.satellite-two {
  bottom: 6px;
  left: -10px;
  width: 5px;
  height: 5px;
  background: #1976d2;
}

@keyframes gilo-pulse-ring {
  0%,
  100% {
    opacity: 0.45;
    transform: scale(1);
  }
  50% {
    opacity: 0.9;
    transform: scale(1.04);
  }
}

@media (prefers-reduced-motion: reduce) {
  .gilo-avatar * {
    animation: none !important;
    transition: none !important;
  }
}

@media (max-width: 768px) {
  .is-hero {
    width: 64px;
    height: 64px;
    margin: 6px auto 14px;
  }
}
</style>
