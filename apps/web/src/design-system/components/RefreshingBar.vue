<template>
  <Transition name="gl-panel-fade">
    <div v-if="active" class="gl-refresh-bar-wrap" role="status" aria-live="polite" :aria-label="label">
      <div class="gl-refresh-bar" />
    </div>
  </Transition>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    active: boolean
    label?: string
  }>(),
  {
    label: '正在更新数据',
  },
)
</script>

<style scoped>
.gl-refresh-bar-wrap {
  width: 100%;
  pointer-events: none;
}
</style>
