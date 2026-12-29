<template>
  <div class="gl-theme-panel">
    <div class="gl-tp-group">
      <div class="gl-tp-label">外观模式</div>
      <SegmentedControl
        :model-value="preference.mode"
        :options="modeOptions"
        full
        @update:model-value="(v) => updateTheme({ mode: v as ThemeMode })"
      />
    </div>

    <div class="gl-tp-group">
      <div class="gl-tp-label">动态主题色</div>
      <div class="gl-swatches">
        <button
          v-for="preset in accentPresets"
          :key="preset.key"
          type="button"
          class="gl-swatch"
          :class="{ 'is-active': preference.accent === preset.key }"
          :style="{ backgroundColor: preset.hex }"
          :aria-label="preset.name"
          :aria-pressed="preference.accent === preset.key"
          :title="preset.name"
          @click="updateTheme({ accent: preset.key })"
        >
          <AppIcon v-if="preference.accent === preset.key" name="tick" :size="14" color="#fff" :stroke-width="2.6" />
        </button>

        <label
          class="gl-swatch gl-swatch--custom"
          :class="{ 'is-active': preference.accent === 'custom' }"
          :style="preference.accent === 'custom' && preference.customHex ? { backgroundColor: preference.customHex } : undefined"
          title="自定义主题色"
        >
          <input
            type="color"
            class="gl-swatch-input"
            :value="preference.customHex || activeSeedHex"
            aria-label="自定义主题色"
            @input="onCustomColor"
          />
          <AppIcon v-if="preference.accent !== 'custom'" name="plus" :size="15" />
          <AppIcon v-else name="tick" :size="14" color="#fff" :stroke-width="2.6" />
        </label>
      </div>
    </div>

    <div class="gl-tp-group">
      <div class="gl-tp-label">玻璃材质层级</div>
      <div class="gl-tier-list">
        <button
          v-for="tier in glassTiers"
          :key="tier.key"
          type="button"
          class="gl-tier-card"
          :class="{ 'is-active': preference.glassTier === tier.key }"
          :aria-pressed="preference.glassTier === tier.key"
          @click="updateTheme({ glassTier: tier.key as GlassTier })"
        >
          <div class="gl-tier-head">
            <strong>{{ tier.label }}</strong>
            <span v-if="preference.glassTier === tier.key" class="gl-badge gl-badge--accent">当前</span>
          </div>
          <small>{{ tier.description }}</small>
        </button>
      </div>
    </div>

    <div class="gl-tp-row">
      <div>
        <strong>减少动态效果</strong>
        <small>关闭弹簧与环境光动画（系统开启时自动生效）</small>
      </div>
      <button
        type="button"
        role="switch"
        class="gl-switch"
        :aria-checked="preference.reducedMotion"
        @click="updateTheme({ reducedMotion: !preference.reducedMotion })"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { GlassTier, ThemeMode } from '@gaitlogic/shared'
import { useTheme } from '../composables/useTheme'
import SegmentedControl from './SegmentedControl.vue'
import AppIcon from './AppIcon.vue'

const { preference, accentPresets, themeModes, glassTiers, activeSeedHex, updateTheme } = useTheme()

const modeOptions = computed(() => themeModes.map((m) => ({ value: m.key, label: m.label })))

function onCustomColor(event: Event) {
  const input = event.target as HTMLInputElement
  if (input?.value) {
    updateTheme({ accent: 'custom', customHex: input.value })
  }
}
</script>

<style scoped>
.gl-theme-panel {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.gl-tp-label {
  font-size: 12px;
  font-weight: 680;
  color: var(--mut);
  margin-bottom: 8px;
}

.gl-swatches {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.gl-swatch {
  position: relative;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 2px solid rgba(255, 255, 255, 0.55);
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: transform var(--dur-fast) var(--spring), box-shadow var(--dur-fast) ease;
}

.gl-swatch:hover {
  transform: scale(1.08);
}

.gl-swatch.is-active {
  transform: scale(1.12);
  box-shadow: 0 0 0 2px var(--paper), 0 0 0 4px var(--ink);
  border-color: transparent;
}

.gl-swatch--custom {
  background: var(--wash);
  border-color: var(--rule);
  color: var(--mut);
  overflow: hidden;
}

.gl-swatch-input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
  width: 100%;
  height: 100%;
}

.gl-tier-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.gl-tier-card {
  width: 100%;
  text-align: left;
  padding: 11px 13px;
  border-radius: var(--radius-sm);
  background: var(--wash);
  border: 1px solid var(--rule);
  cursor: pointer;
  transition: border-color var(--dur-fast) ease, background-color var(--dur-fast) ease, transform var(--dur-instant) var(--curve);
}

.gl-tier-card:hover {
  border-color: var(--mid);
}

.gl-tier-card:active {
  transform: scale(0.985);
}

.gl-tier-card.is-active {
  background: var(--soft);
  border-color: color-mix(in srgb, var(--vivid) 42%, var(--edge));
}

.gl-tier-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13.5px;
  color: var(--ink);
}

.gl-tier-card small {
  display: block;
  margin-top: 2px;
  font-size: 11.5px;
  color: var(--mut);
}

.gl-tp-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
}

.gl-tp-row strong {
  display: block;
  font-size: 13.5px;
  color: var(--ink);
}

.gl-tp-row small {
  display: block;
  font-size: 11.5px;
  color: var(--mut);
}

.gl-switch {
  width: 44px;
  height: 26px;
  border-radius: 999px;
  border: 0;
  background: var(--field-line);
  padding: 3px;
  position: relative;
  flex-shrink: 0;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease;
}

.gl-switch::before {
  content: "";
  display: block;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.24);
  transition: transform 240ms var(--spring);
}

.gl-switch[aria-checked='true'] {
  background: var(--vivid);
}

.gl-switch[aria-checked='true']::before {
  transform: translateX(18px);
}

@media (max-width: 768px) {
  .gl-swatch {
    width: 40px;
    height: 40px;
  }
}
</style>
