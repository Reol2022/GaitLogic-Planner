<template>
  <div
    class="gl-setting-row"
    :class="{
      'is-disabled': disabled,
      'is-loading': loading,
      'is-stacked-mobile': stackedOnMobile,
    }"
  >
    <div class="gl-setting-row__main">
      <div class="gl-setting-row__copy">
        <div class="gl-setting-row__title-line">
          <strong class="gl-setting-row__title">{{ title }}</strong>
          <span v-if="loading" class="gl-setting-row__spinner" aria-label="处理中" />
        </div>
        <p v-if="description" class="gl-setting-row__desc">{{ description }}</p>
        <div v-if="$slots.meta" class="gl-setting-row__meta">
          <slot name="meta" />
        </div>
      </div>

      <div class="gl-setting-row__control">
        <slot />
      </div>
    </div>

    <div v-if="$slots.error" class="gl-setting-row__error">
      <slot name="error" />
    </div>
  </div>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    title: string
    description?: string
    disabled?: boolean
    loading?: boolean
    stackedOnMobile?: boolean
  }>(),
  {
    description: '',
    disabled: false,
    loading: false,
    stackedOnMobile: false,
  },
)
</script>

<style scoped>
.gl-setting-row {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 68px;
  padding: 16px 20px;
  transition: background-color var(--dur-fast) ease, opacity var(--dur-fast) ease;
}

.gl-setting-row + .gl-setting-row {
  border-top: 1px solid var(--rule);
}

.gl-setting-row:hover:not(.is-disabled) {
  background: color-mix(in srgb, var(--wash) 45%, transparent);
}

.gl-setting-row.is-disabled {
  opacity: 0.72;
}

.gl-setting-row__main {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-width: 0;
}

.gl-setting-row__copy {
  flex: 1 1 0;
  min-width: 0;
}

.gl-setting-row__title-line {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.gl-setting-row__title {
  margin: 0;
  font-size: 14.5px;
  font-weight: 680;
  line-height: 1.4;
  color: var(--ink);
  overflow-wrap: break-word;
}

.gl-setting-row__spinner {
  width: 13px;
  height: 13px;
  border-radius: 50%;
  border: 2px solid var(--rule);
  border-top-color: var(--vivid);
  animation: gl-spin 0.7s linear infinite;
  flex-shrink: 0;
}

.gl-setting-row__desc {
  margin: 4px 0 0;
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--mut);
  overflow-wrap: break-word;
}

.gl-setting-row__meta {
  margin-top: 6px;
  font-size: 12px;
  color: var(--dim);
}

.gl-setting-row__control {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: flex-end;
}

.gl-setting-row__error {
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--err);
  padding: 8px 12px;
  border-radius: var(--radius-xs);
  background: var(--err-bg);
  border: 1px solid color-mix(in srgb, var(--err) 28%, transparent);
}

.gl-setting-row__error :deep(p) {
  margin: 0;
}

@media (max-width: 640px) {
  .gl-setting-row {
    padding: 14px 16px;
  }

  .gl-setting-row.is-stacked-mobile .gl-setting-row__main {
    flex-direction: column;
    align-items: stretch;
    gap: 12px;
  }

  .gl-setting-row.is-stacked-mobile .gl-setting-row__control {
    width: 100%;
    justify-content: flex-start;
  }

  .gl-setting-row.is-stacked-mobile .gl-setting-row__control :deep(.el-select),
  .gl-setting-row.is-stacked-mobile .gl-setting-row__control :deep(.el-input),
  .gl-setting-row.is-stacked-mobile .gl-setting-row__control :deep(select) {
    width: 100%;
  }
}
</style>
