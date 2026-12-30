<template>
  <header class="app-page-header">
    <div class="app-page-header__copy">
      <div v-if="eyebrow" class="app-page-header__eyebrow">{{ eyebrow }}</div>
      <h1>{{ title }}</h1>
      <p v-if="subtitle">{{ subtitle }}</p>
    </div>
    <div v-if="$slots.actions" class="app-page-header__actions">
      <slot name="actions" />
    </div>
  </header>
</template>

<script setup lang="ts">
defineProps<{
  title: string;
  subtitle?: string;
  eyebrow?: string;
}>();
</script>

<style scoped>
.app-page-header__eyebrow {
  margin-bottom: 4px;
  color: var(--gl-brand);
  font-size: 12px;
  font-weight: 650;
  letter-spacing: 0.03em;
}
</style>
