<template>
  <span class="gl-status-badge" :class="`tone-${tone}`">
    <span class="gl-status-dot" aria-hidden="true" />
    <span>{{ label }}</span>
  </span>
</template>

<script setup lang="ts">
defineProps<{
  label: string;
  tone?: "success" | "info" | "warning" | "danger" | "neutral" | "brand";
}>();
</script>

<style scoped>
.gl-status-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border: 1px solid var(--gl-neutral-status-border);
  border-radius: var(--gl-radius-pill);
  background: var(--gl-neutral-status-bg);
  color: var(--gl-text-secondary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.35;
  white-space: nowrap;
}

.gl-status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  flex-shrink: 0;
}

.tone-success {
  border-color: var(--gl-success-border);
  background: var(--gl-success-bg);
  color: var(--gl-success-text);
}

.tone-info {
  border-color: var(--gl-info-border);
  background: var(--gl-info-bg);
  color: var(--gl-info-text);
}

.tone-brand {
  border-color: var(--gl-brand-border);
  background: var(--gl-brand-soft);
  color: var(--gl-brand-strong);
}

.tone-warning {
  border-color: var(--gl-warning-border);
  background: var(--gl-warning-bg);
  color: var(--gl-warning-text);
}

.tone-danger {
  border-color: var(--gl-danger-border);
  background: var(--gl-danger-bg);
  color: var(--gl-danger-text);
}
</style>
