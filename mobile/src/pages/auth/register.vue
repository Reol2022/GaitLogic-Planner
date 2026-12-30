<template>
  <scroll-view :class="themeClass" :style="themeStyle" scroll-y class="screen" :scroll-into-view="keyboard.state.scrollTarget">
    <view class="auth-layout">
      <view class="intro">
        <text class="intro-title">开始记录，
跑得更清醒。</text>
        <text class="intro-sub">个人跑者 · 数据隔离 · 可控 AI 助手</text>
        <view class="orbit" />
        <view class="orbit second" />
        <view class="orbit third" />
      </view>

      <view class="page login-page">
        <view class="brand-row"><BrandMark /></view>
        <text class="title login-title">注册账号</text>
        <text class="subtitle">注册权限以服务端当前设置为准。已有账号可以直接返回登录。</text>
        <StatePanel :loading="loading" :error="error" @retry="load" />
        <view v-if="allowed" class="card login-form">
          <view id="reg-username" class="field-wrap"><text class="field-label first-label">用户名</text><input v-model="username" class="input" :disabled="busy" :maxlength="64" :adjust-position="false" :always-embed="true" :cursor-spacing="28" @focus="keyboard.onFocus('reg-username', $event)" @blur="keyboard.onBlur" @keyboardheightchange="keyboard.onKeyboardHeightChange" /></view>
          <view id="reg-nickname" class="field-wrap"><text class="field-label">昵称（选填）</text><input v-model="nickname" class="input" :disabled="busy" :maxlength="64" :adjust-position="false" :always-embed="true" :cursor-spacing="28" @focus="keyboard.onFocus('reg-nickname', $event)" @blur="keyboard.onBlur" @keyboardheightchange="keyboard.onKeyboardHeightChange" /></view>
          <view id="reg-email" class="field-wrap"><text class="field-label">邮箱（选填）</text><input v-model="email" class="input" :disabled="busy" :maxlength="255" :adjust-position="false" :always-embed="true" :cursor-spacing="28" @focus="keyboard.onFocus('reg-email', $event)" @blur="keyboard.onBlur" @keyboardheightchange="keyboard.onKeyboardHeightChange" /></view>
          <view id="reg-password" class="field-wrap"><text class="field-label">密码</text><input v-model="password" class="input" password :disabled="busy" :maxlength="128" :adjust-position="false" :always-embed="true" :cursor-spacing="28" @focus="keyboard.onFocus('reg-password', $event)" @blur="keyboard.onBlur" @keyboardheightchange="keyboard.onKeyboardHeightChange" /></view>
          <view id="reg-confirm" class="field-wrap"><text class="field-label">再次输入密码</text><input v-model="confirmation" class="input" password :disabled="busy" :maxlength="128" :adjust-position="false" :always-embed="true" :cursor-spacing="28" @focus="keyboard.onFocus('reg-confirm', $event)" @blur="keyboard.onBlur" @keyboardheightchange="keyboard.onKeyboardHeightChange" /></view>
          <button class="primary submit-btn" :disabled="busy" @click="submit">{{ busy ? '正在注册…' : '注册账号' }}</button>
        </view>
        <text v-if="!loading && !allowed && !error" class="notice-text">当前暂未开放公开注册。</text>
        <view v-if="notice" class="inline-success-box"><text class="inline-success-text">{{ notice }}</text></view>
        <button class="secondary back-btn" :disabled="busy" @click="platform.relaunch('/pages/auth/login')">返回登录</button>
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
import { PageScope } from '../../services/page-scope'
import StatePanel from '../../components/common/StatePanel.vue'

const username = ref(''); const nickname = ref(''); const email = ref(''); const password = ref(''); const confirmation = ref(''); const notice = ref(''); const error = ref(''); const allowed = ref(false); const loading = ref(false); const busy = ref(false)
const scope = new PageScope(() => auth.epoch())
async function load(): Promise<void> {
  const version = scope.begin(); loading.value = true; allowed.value = false; error.value = ''
  try { const result = await scope.wait(api.get<{ allow_public_registration: boolean }>('/system-settings')); if (scope.current(version)) allowed.value = result.allow_public_registration === true }
  catch (e) { if (scope.current(version)) error.value = e instanceof Error ? e.message : '无法确认注册配置，请重试' } finally { if (scope.current(version)) loading.value = false }
}
async function submit(): Promise<void> {
  if (busy.value || !allowed.value) return; if (!username.value.trim() || !password.value) { error.value = '请填写用户名和密码'; return }; if (password.value !== confirmation.value) { error.value = '两次密码不一致'; return }
  const version = scope.begin(); busy.value = true; error.value = ''
  try { await scope.wait(api.post('/auth/register', { username: username.value.trim(), password: password.value, email: email.value.trim() || null, nickname: nickname.value.trim() || null })); if (scope.current(version)) { notice.value = '账号已注册，请返回登录。'; allowed.value = false } }
  catch (e) { if (scope.current(version)) error.value = (e instanceof Error ? e.message : '注册失败') + '。超时后请先尝试登录，不重复注册。' } finally { password.value = ''; confirmation.value = ''; if (scope.current(version)) busy.value = false }
}
const keyboard = useKeyboardAvoidance()
function hide(): void { keyboard.reset(); scope.stop(); username.value = ''; nickname.value = ''; email.value = ''; password.value = ''; confirmation.value = ''; allowed.value = false; busy.value = false }
onShow(() => { void load() }); onHide(hide); onUnload(hide)
const themeClass = useTheme()
</script>

<style scoped>
.first-label { margin-top: 2px; }
.login-form { padding: 22px; }
.submit-btn, .back-btn { width: 100%; max-width: none !important; }
</style>
