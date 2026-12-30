<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/profile/settings" />
  <!-- #endif -->
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen" :scroll-into-view="keyboard.state.scrollTarget"><view class="page">
    <view class="page-heading"><view class="heading-mark" /><text class="title">应用设置</text></view>
    <AppearancePanel/>
    <view class="card">
      <view class="row"><view class="col"><text class="item-title">今日页优先显示活动</text><text class="muted">{{ activityFirst ? '活动优先 · 收起已记录当天的课表' : '进度优先 · 同时显示课表与活动' }}</text></view><switch :checked="activityFirst" aria-label="今日页优先显示活动" color="#ff732c" @change="changeTodayLayout" /></view>
      <text v-if="layoutError" class="error-text spaced">{{ layoutError }}</text>
    </view>
    <view v-if="auth.state.user != null" class="card"><text class="item-title">AI 训练计划写入</text><text class="muted">管理写入权限，查看并处理课表提案。</text><button class="secondary" @click="platform.navigate('/pages/profile/mcp-plan-write')">权限与提案</button></view>
    <view id="settings-api-wrap" class="card"><text class="item-title">API 服务地址</text><text class="field-label">HTTPS URL · 以 /api 结尾</text><input v-model="baseUrl" class="input" placeholder="https://your-host/api" :maxlength="240" :adjust-position="false" :always-embed="true" :cursor-spacing="28" @focus="keyboard.onFocus('settings-api-wrap', $event)" @blur="keyboard.onBlur" @keyboardheightchange="keyboard.onKeyboardHeightChange" />
      <text class="muted spaced">保存前请确认服务来源。地址变更会退出账号，并清空导航栈返回登录页。</text>
      <text v-if="error.length > 0" class="error-text spaced">{{ error }}</text><text v-if="notice.length > 0" class="notice-text spaced">{{ notice }}</text>
      <button class="primary" @click="save">保存 API 地址</button><button class="secondary" @click="platform.copy(getApiBaseUrl())">复制当前已保存地址</button>
    </view>
    <view class="card"><text class="item-title">关于 GaitLogic</text><text class="body">统一前端 · 0.1.0</text><text class="muted spaced">训练详情、统计和设备状态均为只读。AI 回答仅辅助理解与课表草稿，不会在本页自动应用为正式计划。</text></view>
    <button class="secondary" @click="back">{{ auth.state.user != null ? '返回我的' : '返回登录' }}</button>
    <view :style="{ height: keyboard.state.spacerHeight + 'px' }" />
  </view></scroll-view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import AppearancePanel from '../../components/common/AppearancePanel.vue'
import { useTheme, themeStyle } from '../../services/theme'
import { useKeyboardAvoidance } from '../../services/keyboard'
import { activityFirst, restoreTodayLayout, setActivityFirst } from '../../services/today-layout'
import { ref } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { auth, platform } from '../../services/runtime'
import { getApiBaseUrl, setApiBaseUrl } from '../../config/environment'
const baseUrl = ref(''); const error = ref(''); const notice = ref('')

const layoutError = ref('')
function changeTodayLayout(event: Event | { detail: { value: boolean } }): void {
  layoutError.value = setActivityFirst((event as CustomEvent<{value:boolean}>).detail.value) ? '' : '暂时无法保存今日页布局，请重试。'
}
function save(): void {
  try {
    const previous = getApiBaseUrl(); const next = baseUrl.value.trim().replace(/\/+$/, '')
    if (next.toLowerCase().includes('example.invalid')) { error.value = '请填写真实、可信的 API 地址，不保存占位地址。'; return }
    setApiBaseUrl(next); error.value = ''; notice.value = '地址已保存'
    if (previous !== getApiBaseUrl()) { auth.logout(); platform.relaunch('/pages/auth/login') }
  } catch { error.value = '地址无效。只接受 HTTPS 地址，且必须以 /api 结尾。'; notice.value = '' }
}
function back(): void { if (auth.state.user != null) platform.tab('/pages/profile/index'); else platform.relaunch('/pages/auth/login') }
const keyboard = useKeyboardAvoidance()
onShow(() => { baseUrl.value = getApiBaseUrl(); restoreTodayLayout() })
onHide(() => keyboard.reset())
onUnload(() => keyboard.reset())
const themeClass = useTheme()
</script>

