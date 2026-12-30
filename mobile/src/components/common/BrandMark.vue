<template>
  <view class="gl-brand">
    <view class="gl-brand-icon">
      <AppIcon name="logo" :size="small ? 24 : 24" :color="vivid" />
    </view>
    <text v-if="!small" class="gl-name">GaitLogic</text>
  </view>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { themeTokens } from '../../services/theme'
import AppIcon from './AppIcon.vue'

defineProps<{ small?: boolean }>()
const vivid = computed(() => themeTokens.value['--vivid'])
</script>

<style scoped>
.gl-brand {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 8px;
}
.gl-brand-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--vivid);
  flex-shrink: 0;
}
.gl-name {
  font-family: Arial, -apple-system, sans-serif;
  font-style: italic;
  font-weight: 900;
  font-size: 20px;
  line-height: 1;
  color: var(--ink);
  letter-spacing: -1.1px;
  white-space: nowrap;
}
</style>
