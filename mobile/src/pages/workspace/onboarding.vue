<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/workspace/onboarding" />
  <!-- #endif -->
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen">
    <view class="page onboarding-page">
      <view class="brand-row">
        <view class="brand-mark">
          <view class="brand-stroke" />
          <view class="brand-stroke brand-stroke-long" />
          <view class="brand-stroke" />
        </view>
        <text class="brand-name">GaitLogic</text>
      </view>

      <view class="step-row">
        <view :class="step === 1 ? 'step-pill step-pill-active' : step > 1 ? 'step-pill step-pill-done' : 'step-pill'">
          <text :class="step === 1 ? 'step-pill-text step-pill-text-active' : step > 1 ? 'step-pill-text step-pill-text-done' : 'step-pill-text'">1. 选择方式</text>
        </view>
        <view :class="step === 2 ? 'step-pill step-pill-active' : step > 2 ? 'step-pill step-pill-done' : 'step-pill'">
          <text :class="step === 2 ? 'step-pill-text step-pill-text-active' : step > 2 ? 'step-pill-text step-pill-text-done' : 'step-pill-text'">2. 连接设备</text>
        </view>
        <view :class="step === 3 ? 'step-pill step-pill-last step-pill-active' : 'step-pill step-pill-last'">
          <text :class="step === 3 ? 'step-pill-text step-pill-text-active' : 'step-pill-text'">3. 开始训练</text>
        </view>
      </view>

      <text class="eyebrow">第 {{ step }} / 3 步</text>
      <text class="title">{{ step === 1 ? '你现在想先做什么？' : step === 2 ? '运动手表可以稍后连接' : '准备好开始了' }}</text>
      <text class="subtitle">已有课表可直接导入，需要计划就从目标开始；也可以先记录训练，不强制创建周期。</text>

      <view v-if="error" class="inline-error-box">
        <text class="error-text">{{ error }}</text>
      </view>

      <view v-if="step === 1" class="guide-options">
        <view class="card guide-card guide-card-primary" role="button" @click="choose('ai')">
          <text class="guide-card-title">AI 制定训练计划</text>
          <text class="muted">3 步填写目标、训练基础与每周安排，先生成草稿，由你确认后启用。</text>
          <text class="guide-card-cta">推荐 · 去设置目标 ›</text>
        </view>
        <view class="card guide-card" role="button" @click="choose('import')">
          <text class="guide-card-title">导入已有课表</text>
          <text class="muted">支持标准 .xlsx 模板，先预览差异与校验结果，再确认写入。</text>
          <text class="guide-card-cta">去导入课表 ›</text>
        </view>
        <view class="card guide-card" role="button" @click="choose('record')">
          <text class="guide-card-title">先记录和了解训练</text>
          <text class="muted">可连接设备或手动记录训练，暂不创建正式训练计划。</text>
          <text class="guide-card-cta">先逛逛今日 ›</text>
        </view>
      </view>

      <view v-else-if="step === 2" class="card guide-panel">
        <text class="item-title">已有运动手表？（可选）</text>
        <text class="body">连接 Garmin 后可读取已有活动与恢复数据，用于自动填充训练基础。不连接也可以正常使用全部计划与记录功能。</text>
        <button class="primary" :disabled="busy" @click="connectDevice">去连接运动设备</button>
        <button class="secondary" :disabled="busy" @click="step = 3">暂不连接，继续</button>
        <text class="muted spaced">连接设备不会自动修改或启用任何训练计划。</text>
      </view>

      <view v-else class="card guide-panel">
        <text class="item-title">{{ mode === 'ai' ? '填写目标 → 预览草稿 → 确认启用' : mode === 'import' ? '上传模板 → 预览校验 → 确认导入' : '同步或记录 → 查看趋势 → 随时制定计划' }}</text>
        <text class="body">正式训练计划只会在你主动确认后改变。缺失的恢复指标或未同步数据不会阻止你开始使用，随时可在「我的」页面重新打开引导。</text>
        <button class="primary" :disabled="busy" @click="finish">{{ mode === 'ai' ? '开始制定训练计划' : mode === 'import' ? '前往导入已有课表' : '进入今日训练' }}</button>
      </view>

      <view class="guide-footer">
        <button v-if="step > 1" class="secondary" :disabled="busy" @click="step--">返回上一步</button>
        <button class="quiet-action" :disabled="busy" @click="skip">{{ busy ? '正在处理…' : '暂时跳过，进入今日' }}</button>
      </view>
    </view>
  </scroll-view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import { ref } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { useTheme, themeStyle } from '../../services/theme'
import { api, auth, requireAuth, platform } from '../../services/runtime'
import { PageScope } from '../../services/page-scope'

type GuideMode = 'ai' | 'import' | 'record'
const step = ref(1)
const mode = ref<GuideMode>('ai')
const busy = ref(false)
const error = ref('')
const scope = new PageScope(() => auth.epoch())

function choose(next: GuideMode): void {
  mode.value = next
  step.value = 2
  error.value = ''
}

async function markSkipped(version: number): Promise<void> {
  try {
    await scope.wait(api.post('/onboarding/skip', {}))
  } catch {
    if (!scope.current(version)) return
    // Best-effort sync; still let the user proceed without trapping them.
  }
}

async function connectDevice(): Promise<void> {
  if (busy.value) return
  busy.value = true
  const version = scope.begin()
  try {
    if (!await requireAuth() || !scope.current(version)) return
    await markSkipped(version)
    if (scope.current(version)) platform.navigate('/pages/workspace/garmin-settings')
  } finally {
    if (scope.current(version)) busy.value = false
  }
}

async function finish(): Promise<void> {
  if (busy.value) return
  busy.value = true
  const version = scope.begin()
  try {
    if (!await requireAuth() || !scope.current(version)) return
    if (mode.value === 'record') {
      await markSkipped(version)
      if (scope.current(version)) platform.tab('/pages/today/index')
      return
    }
    if (mode.value === 'ai') platform.navigate('/pages/workspace/ai-plan')
    else platform.navigate('/pages/workspace/imports')
  } finally {
    if (scope.current(version)) busy.value = false
  }
}

async function skip(): Promise<void> {
  if (busy.value) return
  busy.value = true
  const version = scope.begin()
  try {
    if (!await requireAuth() || !scope.current(version)) return
    await markSkipped(version)
    if (scope.current(version)) platform.tab('/pages/today/index')
  } finally {
    if (scope.current(version)) busy.value = false
  }
}

function hide(): void {
  scope.stop()
  busy.value = false
  error.value = ''
}

onShow(() => { void requireAuth() })
onHide(hide)
onUnload(hide)
const themeClass = useTheme()
</script>

<style scoped>
.onboarding-page { padding-top: 24px; }
.guide-options { display: flex; flex-direction: column; margin-top: 6px; }
.guide-card { padding: 18px; margin-bottom: 12px; }
.guide-card-primary { background-color: var(--tone-blue-soft); border-color: var(--tone-brand); }
.guide-card-title { font-size: 17px; font-weight: 700; color: var(--tone-text); margin-bottom: 6px; }
.guide-card-cta { font-size: 13px; font-weight: 600; color: var(--tone-brand); margin-top: 10px; }
.guide-panel { padding: 20px; }
.guide-footer { display: flex; flex-direction: column; margin-top: 8px; }
</style>
