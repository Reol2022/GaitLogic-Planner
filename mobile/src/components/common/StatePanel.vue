<template>
  <view v-if="refreshing && !loading && error.length === 0" class="mp-refresh-bar" aria-label="正在更新">
    <view class="mp-refresh-fill" />
  </view>
  <view v-if="loading || error.length > 0 || empty" :class="['state-panel', { 'state-dark': dark, 'state-skel': loading && error.length === 0 }]">
    <view v-if="loading && error.length === 0">
      <view v-if="variant === 'metrics'" class="skel-metrics">
        <view class="loading-bar skel-metric-box" />
        <view class="loading-bar skel-metric-box" />
        <view class="loading-bar skel-metric-box" />
      </view>
      <view v-else-if="variant === 'chart'" class="skel-chart">
        <view class="loading-bar skel-chart-title" />
        <view class="skel-chart-bars">
          <view class="loading-bar skel-bar-1" />
          <view class="loading-bar skel-bar-2" />
          <view class="loading-bar skel-bar-3" />
          <view class="loading-bar skel-bar-4" />
          <view class="loading-bar skel-bar-5" />
          <view class="loading-bar skel-bar-6" />
          <view class="loading-bar skel-bar-7" />
        </view>
      </view>
      <view v-else-if="variant === 'list'" class="skel-list">
        <view class="skel-row">
          <view class="loading-bar skel-dot" />
          <view class="skel-lines">
            <view class="loading-bar loading-mid" />
            <view class="loading-bar loading-long" />
          </view>
        </view>
        <view class="skel-row">
          <view class="loading-bar skel-dot" />
          <view class="skel-lines">
            <view class="loading-bar loading-short" />
            <view class="loading-bar loading-mid" />
          </view>
        </view>
      </view>
      <view v-else-if="variant === 'card'" class="loading-lines">
        <view class="loading-bar loading-short" />
        <view class="loading-bar skel-hero-num" />
        <view class="loading-bar loading-long" />
      </view>
      <view v-else class="loading-lines">
        <view class="loading-bar loading-short" />
        <view class="loading-bar loading-long" />
        <view class="loading-bar loading-mid" />
      </view>
    </view>
    <view v-else-if="error.length > 0" class="state-error-row">
      <text class="error-text state-error-msg">{{ error }}</text>
      <button class="secondary state-retry" @click="$emit('retry')">重试</button>
    </view>
    <text v-else-if="empty" class="state-copy">{{ emptyText }}</text>
  </view>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    loading: boolean
    error: string
    empty?: boolean
    emptyText?: string
    dark?: boolean
    refreshing?: boolean
    variant?: 'default' | 'card' | 'metrics' | 'chart' | 'list'
  }>(),
  {
    empty: false,
    emptyText: '尚无记录。无记录不代表已确认休息。',
    refreshing: false,
    variant: 'default',
  },
)
defineEmits<{ (event: 'retry'): void }>()
</script>

<style scoped>
.state-panel {
  padding: 14px 16px;
  margin: 8px 0 12px;
  background-color: var(--wash);
  border: 1px solid var(--rule);
  border-radius: 14px;
}
.state-dark {
  background-color: rgba(255, 255, 255, 0.06);
  border-color: rgba(255, 255, 255, 0.12);
}
.state-copy {
  color: var(--mut);
  font-size: 13px;
  line-height: 20px;
}
.state-dark .state-copy {
  color: var(--hero-muted);
}
.state-error-row {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.state-error-msg {
  font-size: 13px;
  line-height: 20px;
}
.state-retry {
  align-self: flex-start;
  margin: 0;
  min-height: 34px;
  line-height: 34px;
  padding: 0 14px;
  font-size: 12.5px;
}
.loading-lines {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.loading-bar {
  height: 10px;
  border-radius: 6px;
  background-color: var(--rule);
  animation: gl-pulse 1.35s ease-in-out infinite alternate;
}
.loading-short { width: 38%; }
.loading-long { width: 84%; }
.loading-mid { width: 62%; }
.skel-hero-num { width: 46%; height: 28px; border-radius: 8px; }
.skel-metrics {
  display: flex;
  flex-direction: row;
  gap: 10px;
}
.skel-metric-box {
  flex: 1;
  height: 44px;
  border-radius: 10px;
}
.skel-chart {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.skel-chart-title {
  width: 34%;
  height: 12px;
}
.skel-chart-bars {
  display: flex;
  flex-direction: row;
  align-items: flex-end;
  gap: 8px;
  height: 76px;
}
.skel-bar-1 { flex: 1; height: 34%; }
.skel-bar-2 { flex: 1; height: 68%; }
.skel-bar-3 { flex: 1; height: 48%; }
.skel-bar-4 { flex: 1; height: 82%; }
.skel-bar-5 { flex: 1; height: 56%; }
.skel-bar-6 { flex: 1; height: 38%; }
.skel-bar-7 { flex: 1; height: 74%; }
.skel-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.skel-row {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 10px;
}
.skel-dot {
  width: 28px;
  height: 28px;
  border-radius: 14px;
  flex-shrink: 0;
}
.skel-lines {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
@keyframes gl-pulse {
  from { opacity: 0.42; }
  to { opacity: 0.88; }
}
</style>
