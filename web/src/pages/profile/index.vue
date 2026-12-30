<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/profile/index" />
  <!-- #endif -->
  <view :class="themeClass" class="screen">
  <view class="tab-heading"><PageHeader title="我的" /></view>
  <scroll-view @touchstart="navSwipe.start" @touchmove="navSwipe.move" @touchend="navSwipe.end" @touchcancel="navSwipe.cancel" scroll-y class="tab-content"><view class="page shell-page profile-layout">

    <view class="profile-group">
    <StatePanel :loading="loading" :error="error" @retry="load" />
    <view v-if="auth.state.user != null" class="card hero profile-card"><view class="profile-avatar"><text class="profile-initial">{{ (auth.state.user.nickname || auth.state.user.username).slice(0, 1) }}</text></view><view class="col"><text class="hero-title profile-name">{{ auth.state.user.nickname || auth.state.user.username }}</text><text v-if="auth.state.user.nickname" class="profile-handle">{{ auth.state.user.username }}</text></view></view>
    <CycleSummary v-if="visible && auth.state.user" />
    <text class="section-title">我的设备</text><text v-if="deviceNotice" class="muted">{{ deviceNotice }}</text>
    <view v-if="garmin != null" class="card">
      <view class="row"><text class="item-title">Garmin</text><text class="muted">{{ connectionStatus(garmin.status) }}</text></view>
      <view class="device-sync">
        <view class="row device-row"><text class="label">活动同步</text><text class="body">{{ garminSyncTime(garmin.last_successful_sync_at) }}</text></view>
        <view class="row device-row"><text class="label">恢复同步</text><text class="body">{{ garminSyncTime(garmin.recovery_last_successful_sync_at) }}</text></view>
        <text class="muted">时间按设备所在时区显示</text>
      </view>
      <text v-if="garmin.last_error_code != null" class="error-text spaced">最近同步遇到问题，可在数据同步中查看详情。</text>
    </view>
    </view>
    <view class="profile-group">
    <text class="section-title">档案与教练</text>
    <view class="card account-menu">
      <view v-if="auth.state.user != null" class="account-link" role="button" @click="openOnboarding"><image class="account-icon" src="/static/tools/spark.png" /><text class="account-text">新手引导与开始设置</text><text class="account-arrow">›</text></view>
      <view v-if="auth.state.user != null" class="account-link" role="button" @click="platform.navigate('/pages/workspace/status')"><image class="account-icon" src="/static/tools/pulse.png" /><text class="account-text">跑者档案与训练状态</text><text class="account-arrow">›</text></view>
      <view v-if="auth.state.user != null" class="account-link" role="button" @click="platform.navigate('/pages/profile/runner-memory')"><image class="account-icon" src="/static/tools/pulse.png" /><text class="account-text">洛教练记忆</text><text class="account-arrow">›</text></view>
      <view class="account-link" role="button" @click="platform.navigate('/pages/workspace/preferences')"><image class="account-icon" src="/static/tools/prefs.png"/><text class="account-text">教练偏好</text><text class="account-arrow">›</text></view>
      <view class="account-link" role="button" @click="platform.navigate('/pages/workspace/garmin-settings')"><image class="account-icon" src="/static/tools/watch.png" /><text class="account-text">佳明连接</text><text class="account-arrow">›</text></view>
      <view class="account-link" role="button" @click="platform.navigate('/pages/workspace/sync')"><image class="account-icon" src="/static/tools/sync.png" /><text class="account-text">数据同步</text><text class="account-arrow">›</text></view>
      <view class="account-link" role="button" @click="platform.navigate('/pages/profile/settings')"><image class="account-icon" src="/static/tools/rules.png" /><text class="account-text">应用设置</text><text class="account-arrow">›</text></view>
    </view>
    <AppearancePanel tab/>
    <button class="secondary logout-button" @click="logout">退出当前账号</button>
    </view>
  </view></scroll-view>
  </view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import CycleSummary from '../../components/training/CycleSummary.vue'
import AppearancePanel from '../../components/common/AppearancePanel.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import { useTheme } from '../../services/theme'
import { ref } from 'vue'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { api, auth, requireAuth, platform } from '../../services/runtime'
import { tabSwipe } from '../../utils/swipe'
import { connectionStatus } from '../../utils/display'
import { garminSyncTime } from '../../utils/presentation'
import StatePanel from '../../components/common/StatePanel.vue'
interface GarminStatus { connected: boolean; status: string; last_successful_sync_at: string | null; recovery_last_successful_sync_at: string | null; last_error_code: string | null }
import { ApiError } from '../../services/api/client'
const deviceNotice = ref('')
const garmin = ref<GarminStatus | null>(null); const loading = ref(false); const error = ref(''); let generation = 0; let cancel: (() => void) | null = null
function stop(): void { generation++; cancel?.(); cancel = null; loading.value = false; garmin.value = null }
function logout(): void { stop(); auth.logout(); platform.relaunch('/pages/auth/login') }
async function openOnboarding(): Promise<void> {
  try { await api.post('/onboarding/reopen', {}).promise } catch { /* Best-effort server reopen before opening guide. */ }
  platform.navigate('/pages/workspace/onboarding')
}
async function load(): Promise<void> {
  stop(); const current = generation; deviceNotice.value = ''; loading.value = true
  try {
    if (!await requireAuth()) { if (current === generation) error.value = '请登录后查看个人信息。'; return }
    if (current !== generation) return
    const operation = api.get<GarminStatus>('/integrations/garmin/status'); cancel = () => operation.cancel(); const result = await operation.promise
    if (current === generation) { garmin.value = result; error.value = '' }
  } catch (e) {
    if (current !== generation) return
    if (e instanceof ApiError && e.code === 'UNAVAILABLE') { deviceNotice.value = e.message; error.value = ''; return }
    error.value = '账号验证或设备状态读取失败，请检查登录状态后重试。未将失败显示为未连接。' }
  finally { if (current === generation) loading.value = false }
}
const visible=ref(false)
onShow(() => {visible.value=true;void load()});onHide(()=>{visible.value=false;stop()});onUnload(stop)
const navSwipe = tabSwipe('/pages/profile/index', path => platform.tab(path))
const themeClass = useTheme(true)
</script>

<style scoped>
.shell-page { padding-top:0; }
.profile-card { flex-direction:row; align-items:center; background-color: var(--tone-surface); border-color: var(--tone-line); }
.profile-avatar { width: 54px; height: 54px; border-radius: 27px; background-color: var(--tone-blue-soft); display: flex; align-items: center; justify-content: center; margin-right: 16px; }
.profile-name { color:var(--tone-text); margin-bottom:0; }
.profile-handle { color:var(--tone-muted); font-size:13px; }
.account-menu { padding:0 14px; }
.account-link { display:flex; flex-direction:row; align-items:center; width:100%; margin:0; padding:12px 0; border:0; border-bottom:1px solid; border-bottom-color:var(--tone-line); border-radius:0; background-color:var(--tone-surface); }
.account-icon { width:24px; height:24px; margin-right:12px; }
.account-text { flex:1; text-align:left; font-size:15px; color:var(--tone-text); }
.account-arrow { color:var(--tone-muted); font-size:20px; }
.logout-button { color:var(--tone-error); background-color:var(--tone-danger-bg); }
.device-sync { margin-top:5px; border-top:1px solid; border-top-color:var(--tone-line); padding-top:5px; }
.device-row { min-height:31px; }
.profile-initial { color: var(--tone-brand); font-size: 23px; font-weight: 600; }
</style>
