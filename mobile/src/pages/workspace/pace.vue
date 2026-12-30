<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/workspace/pace" />
  <!-- #endif -->
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen" :scroll-into-view="keyboard.state.scrollTarget">
    <view class="page">
      <text class="subtitle">本地计算，无需上传数据。不代表成绩预测或训练处方。</text>

      <view class="grid-2-eq calc-workspace">
        <!-- Left Panel: Inputs & Drum -->
        <view class="card">
          <text class="item-title">计算参数</text>
          <view class="pill-wrap">
            <button
              v-for="(label, idx) in modeLabels"
              :key="label"
              :class="['choice-chip', { 'choice-chip-active': modeIndex === idx }]"
              @click="setMode(String(idx))"
            >{{ label }}</button>
          </view>

          <view v-if="mode !== 'distance'">
            <text class="field-label">快捷距离</text>
            <view class="pill-wrap">
              <button
                v-for="preset in distancePresets"
                :key="preset.label"
                :class="['choice-chip', { 'choice-chip-active': Math.abs(Number(distance) - preset.km) < 0.01 }]"
                @click="distance = String(preset.km)"
              >{{ preset.label }}</button>
            </view>
            <view id="pace-distance-wrap" class="field-wrap">
              <text class="field-label">距离（km）</text>
              <input
                class="input"
                type="digit"
                v-model="distance"
                :adjust-position="false"
                :always-embed="true"
                :cursor-spacing="28"
                @focus="keyboard.onFocus('pace-distance-wrap', $event)"
                @blur="keyboard.onBlur"
                @keyboardheightchange="keyboard.onKeyboardHeightChange"
              />
            </view>
          </view>

          <view v-if="mode === 'pace' || mode === 'distance'" class="wheel-section">
            <text class="field-label">总时间 · {{ clock(total, true) }}</text>
            <ClockWheel :seconds="total" :hours="true" @update="total = $event" />
          </view>
          <view v-if="mode === 'time' || mode === 'distance'" class="wheel-section">
            <text class="field-label">每公里配速 · {{ clock(pace) }}</text>
            <ClockWheel :seconds="pace" :hours="false" @update="pace = $event" />
          </view>
          <view v-if="mode === 'lap'" class="wheel-section">
            <text class="field-label">400 米圈速 · {{ clock(lap) }}</text>
            <ClockWheel :seconds="lap" :hours="false" @update="lap = $event" />
          </view>
        </view>

        <!-- Right Panel: Live Result Hero -->
        <view class="card hero result-pane">
          <text class="hero-label">换算结果（本地实时计算）</text>
          <view v-if="result != null">
            <text class="result-big">{{ primaryResult }}</text>
            <view class="result-rows">
              <view class="data-row"><text class="muted">距离</text><text class="num result-val">{{ result.km.toFixed(4) }} km</text></view>
              <view class="data-row"><text class="muted">总用时</text><text class="num result-val">{{ clock(result.time, true) }}</text></view>
              <view class="data-row"><text class="muted">每公里配速</text><text class="num result-val">{{ clock(result.pace) }} /km</text></view>
              <view class="data-row"><text class="muted">400 米圈速</text><text class="num result-val">{{ clock(result.lap) }}</text></view>
              <view class="data-row"><text class="muted">平均时速</text><text class="num result-val">{{ speed }} km/h</text></view>
            </view>
            <button class="secondary copy-btn" @click="copyResult">复制换算结果</button>
          </view>
          <view v-else class="inline-error-box">
            <text class="error-text">请输入大于 0 的有效距离与非零时间。</text>
          </view>
        </view>
      </view>
      <view :style="{ height: keyboard.state.spacerHeight + 'px' }" />
    </view>
  </scroll-view>
</template>

<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import { useTheme, themeStyle } from '../../services/theme'
import { useKeyboardAvoidance } from '../../services/keyboard'
import { platform } from '../../services/runtime'
import { ref, computed } from 'vue'
import { onHide, onUnload } from '@dcloudio/uni-app'
import ClockWheel from '../../components/common/ClockWheel.vue'
import { convert, clock, distancePresets } from '../../domain/pace'
import type { PaceTarget } from '../../domain/pace'

const modes: PaceTarget[] = ['pace', 'time', 'distance', 'lap']
const modeLabels = ['距离+总时间→配速', '距离+配速→总时间', '总时间+配速→距离', '距离+400m圈速']
const modeIndex = ref(0)
const mode = computed(() => modes[modeIndex.value])
const distance = ref('21.0975')
const total = ref(5400)
const pace = ref(300)
const lap = ref(120)
const result = computed(() => convert(mode.value, Number(distance.value), total.value, pace.value, lap.value))
const primaryResult = computed(() => {
  if (!result.value) return '—'
  if (mode.value === 'time') return clock(result.value.time, true)
  if (mode.value === 'distance') return result.value.km.toFixed(2) + ' km'
  return clock(result.value.pace) + ' /km'
})
const speed = computed(() => {
  if (!result.value || result.value.time <= 0) return '—'
  return (result.value.km / (result.value.time / 3600)).toFixed(2)
})
function copyResult(): void {
  if (!result.value) return
  platform.copy(`${result.value.km.toFixed(2)} km · 用时 ${clock(result.value.time, true)} · 配速 ${clock(result.value.pace)}/km · 400m ${clock(result.value.lap)}`)
}
function setMode(value: string): void { const index = Number(value); if (index >= 0 && index < modes.length) modeIndex.value = index }
const themeClass = useTheme()
const keyboard = useKeyboardAvoidance()
onHide(() => keyboard.reset())
onUnload(() => keyboard.reset())
</script>

<style scoped>
.pill-wrap { display: flex; flex-direction: row; flex-wrap: wrap; gap: 7px; margin-top: 8px; }
.wheel-section { margin-top: 12px; }
.result-pane { padding: 22px; }
.result-big {
  display: block;
  font-family: var(--gl-number);
  font-style: italic;
  font-size: 52px;
  line-height: 1.08;
  font-weight: 800;
  color: var(--num-lg-ink);
  letter-spacing: -0.03em;
  margin: 10px 0 16px;
  font-variant-numeric: tabular-nums;
}
.result-rows { border-top: 1px solid var(--rule); padding-top: 6px; }
.result-val { font-size: 16px; color: var(--ink); }
.copy-btn { width: 100%; max-width: none !important; margin-top: 16px; }
</style>
