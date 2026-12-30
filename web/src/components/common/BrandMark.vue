<template>
  <view class="gl-brand">
    <view class="gl-sign"><view class="gl-cut"/><view class="gl-dash"/></view>
    <text v-if="!small" class="gl-name">GaitLogic</text>
  </view>
</template>
<script setup lang="ts">
defineProps<{small?:boolean}>()
</script>
<style scoped>
.gl-brand {display:flex;align-items:center;gap:11px;flex-direction:row}
.gl-sign {width:22px;height:18px;border:4px solid var(--gl-orange);transform:skew(-24deg);border-radius:8px 1px 6px 8px;position:relative;border-right-width:0}
.gl-cut,.gl-dash {position:absolute;background:var(--gl-orange);right:0}
.gl-cut {bottom:-1px;width:4px;height:8px;border-bottom-right-radius:3px}
.gl-dash {top:3px;height:4px;width:11px}
.gl-name {font:italic 900 21px/1.25 Arial,sans-serif;color:var(--tone-text);letter-spacing:-1.1px;transform:skew(-5deg);-webkit-text-stroke:.5px}
</style>