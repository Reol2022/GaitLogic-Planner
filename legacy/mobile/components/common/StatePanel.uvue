<template>
  <view v-if="loading || error.length > 0 || empty" :class="dark ? 'state-panel state-dark' : 'state-panel'">
    <view v-if="loading && error.length === 0" class="loading-lines">
      <view class="loading-bar loading-short" /><view class="loading-bar" /><text class="state-copy">正在加载…</text>
    </view>
    <text v-if="error.length > 0" :class="dark ? 'error-text state-dark-error' : 'error-text'">{{ error }}</text>
    <text v-if="!loading && error.length === 0 && empty" :class="dark ? 'state-copy state-dark-copy' : 'state-copy'">{{ emptyText }}</text>
    <button v-if="!loading && error.length > 0" class="secondary" @click="$emit('retry')">重新加载</button>
  </view>
</template>
<script setup lang="ts">
withDefaults(defineProps<{ loading: boolean; error: string; empty?: boolean; emptyText?: string; dark?: boolean }>(), { empty: false, emptyText: '尚无记录。无记录不代表已确认休息。' })
defineEmits<{ (event: 'retry'): void }>()
</script>
<style scoped>
.state-panel { padding: 14px 16px; margin: 8px 0 12px; background-color: var(--tone-surface); border: 1px solid; border-color: var(--tone-line); border-radius: 12px; }
.state-copy { color: var(--tone-muted); font-size: 13px; line-height: 21px; }
.state-dark { background-color: var(--tone-control); border-color: var(--tone-line); }
.state-dark-copy { color: var(--tone-muted); }
.state-dark-error { color: var(--tone-error); }
.loading-lines { display: flex; flex-direction: column; }
.loading-bar { height: 9px; width: 72%; border-radius: 5px; margin-bottom: 8px; background-color: var(--tone-control); }
.loading-short { width: 42%; }
</style>
