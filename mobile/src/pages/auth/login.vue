<template>
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen" :scroll-into-view="keyboard.state.scrollTarget">
    <view class="auth-layout">
      <view class="intro">
        <text class="intro-title">每一步，
都有迹可循。</text>
        <text class="intro-sub">训练计划 · 跑步记录 · 周期复盘</text>
        <view class="orbit" />
        <view class="orbit second" />
        <view class="orbit third" />
      </view>

      <view class="page login-page">
        <view class="brand-row"><BrandMark /></view>
        <text class="title login-title">欢迎回来</text>
        <text class="subtitle">登录后查看课表、活动记录与周期复盘</text>

        <view class="card login-form">
          <view id="login-user-wrap" class="field-wrap">
            <text class="field-label first-label">用户名</text>
            <input
              v-model="username"
              class="input username-field"
              :disabled="loading"
              placeholder="请输入用户名"
              :maxlength="100"
              :adjust-position="false"
              :always-embed="true"
              :cursor-spacing="28"
              @focus="keyboard.onFocus('login-user-wrap', $event)"
              @blur="keyboard.onBlur"
              @keyboardheightchange="keyboard.onKeyboardHeightChange"
            />
          </view>
          <view id="login-pass-wrap" class="field-wrap">
            <text class="field-label">密码</text>
            <input
              v-model="password"
              class="input password-field"
              password
              :disabled="loading"
              placeholder="请输入密码"
              :maxlength="256"
              :adjust-position="false"
              :always-embed="true"
              :cursor-spacing="28"
              @focus="keyboard.onFocus('login-pass-wrap', $event)"
              @blur="keyboard.onBlur"
              @keyboardheightchange="keyboard.onKeyboardHeightChange"
              @confirm="submit"
            />
          </view>
          <text v-if="error.length > 0" class="error-text spaced">{{ error }}</text>
          <button class="primary login-submit" :disabled="loading" :loading="loading" @click="submit">{{ loading ? '正在登录…' : '登录' }}</button>
        </view>

        <view class="auth-links">
          <button class="quiet-action" :disabled="loading" @click="platform.navigate('/pages/auth/register')">注册账号</button>
          <text class="link-sep">·</text>
          <button class="quiet-action connection-toggle" :disabled="loading" @click="advanced = !advanced">{{ advanced ? '收起连接设置' : '连接设置' }}</button>
        </view>

        <view v-if="advanced" id="login-api-wrap" class="card spaced">
          <text class="item-title">连接设置</text>
          <text class="muted">日常使用无需修改。切换服务地址会退出当前账号，请仅使用可信服务。</text>
          <text class="field-label">HTTPS API 地址</text>
          <input
            v-model="baseUrl"
            class="input"
            :disabled="loading"
            :maxlength="240"
            :adjust-position="false"
            :always-embed="true"
            :cursor-spacing="28"
            @focus="keyboard.onFocus('login-api-wrap', $event)"
            @blur="keyboard.onBlur"
            @keyboardheightchange="keyboard.onKeyboardHeightChange"
          />
          <button :disabled="loading" class="secondary" @click="saveAddress">保存连接地址</button>
          <text v-if="saved.length > 0" class="notice-text spaced">{{ saved }}</text>
        </view>

        <text class="footer login-footer">训练与健康数据仅用于你的训练管理。AI 建议不替代专业教练、医生或康复师。</text>
        <view :style="{ height: keyboard.state.spacerHeight + 'px' }" />
      </view>
    </view>
  </scroll-view>
</template>

<script setup lang="ts">
import BrandMark from '../../components/common/BrandMark.vue'
import { useTheme, themeStyle } from '../../services/theme'
import { useKeyboardAvoidance } from '../../services/keyboard'
import { ref } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { api, auth, platform } from '../../services/runtime'
import { getApiBaseUrl, setApiBaseUrl } from '../../config/environment'
import { ApiError } from '../../services/api/client'
import { consume } from '../../services/return-path'

const baseUrl = ref('')
const username = ref('')
const password = ref('')
const error = ref('')
const saved = ref('')
const loading = ref(false)
const advanced = ref(!getApiBaseUrl())
const keyboard = useKeyboardAvoidance()
let generation = 0

function saveAddress(): boolean {
  try {
    const value = baseUrl.value.trim().replace(/\/+$/, '')
    if (value.toLowerCase().includes('example.invalid')) { error.value = '请将占位地址替换为你信任的真实 HTTPS API。'; return false }
    const previous = getApiBaseUrl()
    setApiBaseUrl(value)
    if (previous !== getApiBaseUrl()) auth.logout()
    baseUrl.value = getApiBaseUrl(); saved.value = 'API 地址已保存'; error.value = ''; return true
  } catch { error.value = 'API 地址无效：仅接受 HTTPS 地址，并以 /api 结尾。'; return false }
}

async function submit(): Promise<void> {
  if (loading.value) return
  if (!saveAddress()) { advanced.value = true; return }
  if (username.value.trim().length === 0 || password.value.length === 0) { error.value = '请输入用户名和密码。'; return }
  loading.value = true; const current = ++generation
  try {
    await auth.login(username.value.trim(), password.value)
    if (current !== generation) return
    if (auth.state.user == null) { error.value = '登录未完成，请重试。'; return }
    password.value = ''; error.value = ''; loading.value = false
    let showWelcome = false
    try {
      const onboarding = await api.get<{ should_show_welcome?: boolean }>('/onboarding/status').promise
      showWelcome = onboarding?.should_show_welcome === true
    } catch { showWelcome = false }
    if (current !== generation) return
    const target = consume()
    if (target) platform.relaunch(target)
    else if (showWelcome) platform.relaunch('/pages/workspace/onboarding')
    else platform.tab('/pages/today/index')
  } catch (cause: unknown) { if (current === generation) error.value = cause instanceof ApiError ? cause.message : '登录失败，请检查账号、API 地址和网络后重试。' }
  finally { if (current === generation) { loading.value = false; password.value = '' } }
}

function stop(): void { keyboard.reset(); generation++; if (loading.value) auth.logout(); loading.value = false; password.value = '' }
onShow(() => { baseUrl.value = getApiBaseUrl() })
onHide(stop)
onUnload(stop)
const themeClass = useTheme()
</script>

<style scoped>
.login-page { padding-top: 36px; }
.first-label { margin-top: 2px; }
.login-form { padding: 22px; }
.login-submit { width: 100%; max-width: none !important; margin-top: 18px; }
.auth-links {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: center;
  gap: 10px;
  margin-top: 6px;
}
.link-sep { color: var(--dim); font-size: 13px; }
.login-footer { text-align: center; margin-top: 16px; }
</style>
