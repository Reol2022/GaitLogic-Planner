<template>
  <span
    class="gl-type-badge"
    :class="{ 'is-compact': compact }"
    :style="{
      '--badge-color': meta.color,
      '--badge-bg': meta.bg,
      '--badge-border': meta.border,
    }"
  >
    <span class="gl-type-dot" aria-hidden="true" />
    <span>{{ compact ? meta.shortLabel : meta.label }}</span>
  </span>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { getTrainingTypeMeta } from "@/utils/trainingTypeStyle";

const props = defineProps<{
  type?: string | null;
  compact?: boolean;
}>();

const meta = computed(() => getTrainingTypeMeta(props.type));
</script>

<style scoped>
.gl-type-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  border: 1px solid var(--badge-border);
  border-radius: var(--gl-radius-pill);
  background: var(--badge-bg);
  color: var(--badge-color);
  font-size: 12px;
  font-weight: 600;
  line-height: 1.3;
  white-space: nowrap;
}

.gl-type-badge.is-compact {
  padding: 2px 6px;
  gap: 4px;
  font-size: 11px;
}

.gl-type-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--badge-color);
  flex-shrink: 0;
}
</style>

<style>
html.theme-dark .gl-type-badge {
  background: color-mix(in srgb, var(--badge-color) 18%, transparent);
  border-color: color-mix(in srgb, var(--badge-color) 32%, transparent);
  color: color-mix(in srgb, var(--badge-color) 82%, #ffffff);
}
</style>
