<template>
  <view class="card appearance">
    <view class="row appearance-head">
      <text class="item-title appearance-title">外观与主题</text>
      <text class="muted">本地保存</text>
    </view>
    <view class="seg-ctrl seg-3 modes">
      <view
        class="seg-thumb"
        :style="{ transform: 'translateX(' + (modeIndex * 100) + '%)' }"
      />
      <button
        v-for="item in modes"
        :key="item.key"
        :class="['seg-btn', 'mode-btn', { 'seg-active': item.key === appearance.mode }]"
        :aria-pressed="item.key === appearance.mode"
        @click="save({ mode: item.key })"
      >{{ item.name }}</button>
    </view>
    <view class="swatches-row">
      <view class="swatches">
        <button
          v-for="item in accents"
          :key="item.key"
          :aria-label="item.shortName"
          :title="item.name"
          :aria-pressed="appearance.accent === item.key"
          class="swatch"
          :class="{ picked: appearance.accent === item.key }"
          @click="save({ accent: item.key })"
        >
          <view :style="{ backgroundColor: item.color }" class="swatch-inner" />
        </button>
      </view>
      <!-- #ifdef H5 -->
      <label class="custom-color-wrap" :class="{ picked: appearance.accent === 'custom' }" title="自定义主题色">
        <view class="custom-dot" :style="{ backgroundColor: currentHex }" />
        <component
          :is="'input'"
          type="color"
          class="custom-color-native"
          :value="currentHex"
          aria-label="自定义主题色"
          @input="onCustomColor"
        />
        <text class="custom-color-label">{{ appearance.accent === 'custom' ? currentHex.toUpperCase() : '自定义' }}</text>
      </label>
      <!-- #endif -->
    </view>
    <view class="row motion-row">
      <text class="body">减少动态效果</text>
      <switch :checked="appearance.reduced" :color="accentHex" @change="save({ reduced: !appearance.reduced })" />
    </view>
    <text v-if="error" class="error-text">{{ error }}</text>
  </view>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { modes, accents, appearance, activeSeed, activeAccentHex, updateAppearance, isValidHex } from '../../services/theme'

const props = defineProps<{ tab?: boolean }>()
const error = ref('')
const modeIndex = computed(() => Math.max(0, modes.findIndex((m) => m.key === appearance.value.mode)))
const accentHex = computed(() => activeAccentHex.value)
const currentHex = computed(() => activeSeed.value)

function save(value: Parameters<typeof updateAppearance>[0]) {
  error.value = updateAppearance(value, !!props.tab) ? '' : '无法保存本机外观设置，请重试。'
}

function onCustomColor(event: Event) {
  const target = event.target as HTMLInputElement | null
  const val = target?.value || ''
  if (isValidHex(val)) {
    save({ accent: 'custom', customColor: val })
  }
}
</script>

<style scoped>
.appearance {
  padding: 18px;
}
.appearance-head {
  margin-bottom: 12px;
}
.appearance-title {
  margin-bottom: 0;
}
.modes {
  position: relative;
  display: flex;
  flex-direction: row;
  padding: 4px;
  border-radius: 14px;
  background-color: var(--wash);
  border: 1px solid var(--rule);
  margin: 0 0 14px;
}
.seg-thumb {
  position: absolute;
  top: 4px;
  bottom: 4px;
  left: 4px;
  width: calc((100% - 8px) / 3);
  border-radius: 10px;
  background-color: var(--paper);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
  transition: transform 0.22s var(--gl-curve);
  pointer-events: none;
}
.seg-btn {
  flex: 1;
  position: relative;
  z-index: 1;
  margin: 0;
  padding: 0;
  height: 34px;
  line-height: 34px;
  font-size: 13px;
  font-weight: 550;
  color: var(--mut);
  background-color: transparent;
  border: 0;
  border-radius: 10px;
}
.seg-active {
  color: var(--ink);
  font-weight: 650;
}
.swatches-row {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 6px 0 14px;
  flex-wrap: wrap;
}
.swatches {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 6px;
}
.swatch {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  margin: 0;
  background-color: transparent;
  width: 34px;
  height: 34px;
  border: 2px solid transparent;
  border-radius: 50%;
}
.swatch-inner {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.08);
}
.swatch.picked {
  border-color: var(--ink);
}
.custom-color-wrap {
  position: relative;
  display: inline-flex;
  flex-direction: row;
  align-items: center;
  gap: 6px;
  padding: 5px 11px 5px 7px;
  border-radius: 999px;
  background-color: var(--wash);
  border: 1.5px solid var(--rule);
  cursor: pointer;
  overflow: hidden;
}
.custom-color-wrap.picked {
  border-color: var(--ink);
}
.custom-dot {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 1px solid rgba(0, 0, 0, 0.14);
  flex-shrink: 0;
}
.custom-color-native {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
  border: 0;
  padding: 0;
}
.custom-color-label {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--mut);
  font-variant-numeric: tabular-nums;
}
.motion-row {
  padding-top: 12px;
  border-top: 1px solid var(--rule);
}
</style>
