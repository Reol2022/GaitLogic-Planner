<template>
  <view class="metric-lockup"><text :class="large ? 'metric-main metric-large' : 'metric-main'">{{ value }}</text><text v-if="value !== '暂无' && value !== '—' && unit" class="metric-unit">{{ unit }}</text></view>
</template>
<script setup lang="ts">
defineProps<{ value: string; unit?: string; large?: boolean }>()
</script>
<style scoped>
.metric-lockup { display: flex; flex-direction: row; align-items: flex-end; }
.metric-main { color: var(--tone-text); font-weight: 700; font-size: 20px; line-height: 28px; font-variant-numeric: tabular-nums; }
.metric-large { font-size: 34px; line-height: 42px; }
.metric-unit { color: var(--tone-muted); font-size: 12px; font-weight: 500; line-height: 18px; margin-left: 5px; margin-bottom: 3px; }
</style>
